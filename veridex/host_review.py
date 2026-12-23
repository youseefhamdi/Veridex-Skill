"""Review packets for the current agent. No provider, key, SDK or network calls."""
import json
import re
import triage
from precision import challenges, specific, targets
import contracts
from pathlib import Path

from allocation import cover, coverage_floor, risk
from session_policy import guard



def commands(sub):
    p = sub.add_parser("host_plan", help="Print blinded review tasks for the current AI host")
    p.add_argument("--budget", type=int, default=12, help="Work units for additional challenges only")
    p.add_argument("--output", type=Path, help="Create a new private plan file instead of printing evidence")
    p = sub.add_parser("host_review", help="Record the host agent's responses to the current plan")
    p.add_argument("--answers", required=True, type=Path)


def pilot_cover(tasks, budget, required):
    """Keep the frozen allocator intact. Required costs are outside the pilot allowance."""
    if type(budget) is not int or not 0 <= budget <= 500:
        raise ValueError("Expected integer budget in 0..500")
    pinned = [task for task in tasks if task[0] in required]
    floor = sum(task[1] for task in pinned)
    if floor + budget <= 500:
        return cover(tasks, budget + floor, required=required)
    # Optimize only the discretionary spend, starting from the already
    # covered points. Preserve the frozen allocator's lexicographic objective.
    required = set(required)
    groups = {}
    seen = set()
    for name, cost, value, point in tasks:
        if (name in seen or type(cost) is not int or cost < 1
                or type(value) is not int or value < 0):
            raise ValueError("Invalid challenge")
        seen.add(name)
        if name not in required:
            groups.setdefault(point, []).append((name, cost, value))
    if not required <= seen:
        raise ValueError("Required challenge missing from candidate set")
    covered = {t[3] for t in pinned}
    base = (sum(p.startswith("W") for p in covered), len(covered), sum(t[2] for t in pinned))
    best = {0: (base, tuple(sorted(required)))}
    for point, group in sorted(groups.items()):
        used = {}
        for name, cost, value in sorted(group):
            for spent in range(budget-cost, -1, -1):
                for table, first in ((best, int(point not in covered)), (used, 0)):
                    if spent not in table:
                        continue
                    (weak, count, score), ids = table[spent]
                    objective = (weak + first*point.startswith("W"), count+first, score+value)
                    target = spent+cost
                    if target not in used or objective > used[target][0]:
                        used[target] = objective, ids+(name,)
        for spent, candidate in used.items():
            if spent not in best or candidate[0] > best[spent][0]:
                best[spent] = candidate
    return best[max(best, key=lambda spent: (best[spent][0], -spent))]


def quantity_sources(log,field):
    """Only verified tasks from the same premise may supply point operands."""
    checks = log.audit.get("checks",{})
    eligible = {key for key,c in checks.items() if c.get("verdict")=="supported"
                and c.get("evidence",{}).get("quote")}
    if field=="summary":
        return sorted(eligible)
    if field.startswith("journal/"):
        points = log.audit["journal"][field.split("/",1)[1]]["points"]
        return sorted(k for k in eligible if k.split("/",1)[0] in points)
    point = field.split("/",1)[0]
    return sorted(k for k in eligible if k.split("/",1)[0]==point
                  and (checks[k].get("premise") or 1)==(checks[field].get("premise") or 1))


def plan(log, root, budget, *, pinned=None):
    from prose_math import quantitative_sentences
    from audit import fingerprint
    from second_pass import jobs, CHALLENGE
    tasks, extras, bindings, missing = {}, [], {}, []
    if type(budget) is not int or not 0 <= budget <= 500:
        raise ValueError("Use an integer challenge budget in 0..500")
    from audit import source
    profile = log.audit.get("profile", {})
    network = triage.graph(log)
    lines = source(log, root) if profile or log.audit.get("contracts") else []
    try:
        source_lines = lines or source(log, root)
    except (ValueError, OSError):
        source_lines = lines
    from semantic import Index
    index=Index(lines) if profile or log.audit.get("contracts") else None
    for key, prompt, data, path, binding in jobs(log, root, True):
        if prompt is None:
            missing.append(key)
            continue
        task = dict(instruction=prompt, input=data)
        if index and key.startswith(("W","RQ")):
            task["premises"]=index.check(data["assertion"])[:4]
            task["instruction"] += (
                " Inspect the factual premises and the strongest contrary reading. A retrieval match "
                "or a missing passage is not a verdict. Check questions already answered, scope, "
                "quantifiers, population, baseline, negation, numbers and supplements. Distinguish "
                "missing evidence from inadequate evidence and subjective advice. Use uncertain if "
                "the relevant source is unavailable. Check the entire assertion including unlisted clauses.")
        if (profile or log._session) and key.startswith(("W","RQ")) and list(targets(data["assertion"])):
            task["countercheck"] = specific(data["assertion"],lines)
            task["instruction"] += (
                " Separate factual absence from quality or scope. Inspect the complete paper including "
                "the appendix. Return a rebuttal object with the strongest alternative in alternative, "
                "a concrete explanation in resolution and outcome sustained, answered or uncertain. "
                "For suggested passages include line and quote for the strongest one. Only support a "
                "sustained objection. An unavailable supplement cannot establish absence.")
        if path:
            task["image"] = str(path.relative_to(root)) if log.audit.get("confidential") else str(path.resolve())
            if "pdf_path" in log.audit:
                task["render_page"] = int(path.stem)
        if prompt == CHALLENGE:
            anchor = data["anchor"]
            cost = 1 + int(path is not None) + int("counter" in anchor)
            value = (3 + risk(data["assertion"]) + 5*key.startswith("challenge/W") + 4*("counter" in anchor)
                     + 3*("/C" in key) + 2*(path is not None))
            if profile.get("adaptive"):
                hits = challenges(data["assertion"], lines)
                value += triage.priority(data["assertion"], hits, key.split("/")[-1] in network["tensions"])
                if hits:
                    task["competing_passages"] = hits
            extras.append((key, cost, value, key.split("/")[1]))
        bindings[key] = binding
        tasks[key] = task
    if log.audit.get("rigorous"):
        tasks["synthesis"] = dict(
            instruction="Look for selective reporting, negative baselines and subgroup reversals. "
                        "Check the reviewer summary against the original evidence. Recompute central quantities, "
                        "look for omitted qualifications and contradictions with individual findings. "
                        "Use unsupported for a contradiction and uncertain for missing evidence.",
            input=dict(summary=log.review_outline.summary,
                       points={k: v["input"]["assertion"] for k,v in tasks.items()
                               if not k.startswith(("page/", "challenge/"))}))
        # Even an unfamiliar wording gets a separate, evidence-linked review.
        fields = {"summary": log.review_outline.summary}
        fields.update({k: t["input"]["assertion"] for k,t in tasks.items()
                       if not k.startswith(("page/","challenge/")) and k!="synthesis"})
        fields.update({"journal/"+k: v["finding"] for k,v in log.audit.get("journal", {}).items()})
        for field, text in fields.items():
            for i, sentence in enumerate(quantitative_sentences(text), 1):
                tasks[f"quantity/{field}/{i}"] = dict(
                    instruction="Cite point tasks with exact numeric operands in their verified text quotes. Check population, units, "
                                "direction, denominator and rounding. Report the calculation and cite the task IDs "
                                "in sources. Use uncertain when the inputs cannot be established.",
                    input=dict(statement=sentence, field=field, eligible_sources=quantity_sources(log,field)))
    if log.audit.get("contracts"):
        from screening import scan
        screen = scan(log, lines, reference=False)
        tasks["synthesis"]["input"].update(
            graph=network, screening=screen, inventory={c.id:c.text for c in log.claims})
        if log.audit.get("no_weakness"):
            tasks["synthesis"]["input"]["no_weakness"] = log.audit["no_weakness"]
            tasks["synthesis"]["instruction"] += " Challenge the explicit absence of substantiated weaknesses and its stated scope."
        tasks["synthesis"]["instruction"] += (
            " Reconcile each central assertion with the inventory, including unmatched claims "
            "and secondary claims on matched lines. Explain exclusions or add missing claims "
            "and replan. Inspect secondary evidence for overlooked assertions. Confirm TeX warnings visually. Screening hints never establish defects.")
    if profile or log._session or log.audit.get("contracts"):
        from screening import reading_units
        for start,block in reading_units(lines):
            offset=start-1
            if block:
                tasks[f"extract/{offset+1}"] = dict(
                    instruction="Read the block before the inventory. Recover implicit, negative and hedged "
                                "claims with exact quotes. Keep population, comparators and exceptions. "
                                "Distinguish background, method and evidence. Return spans with line, quote and disposition (claim plus claim ID in claim, or evidence/excluded plus reason) "
                                "or an empty list and explain omissions. Reconcile with the inventory before supporting.",
                    input=dict(start=offset+1, lines=block))
    if profile or log.audit.get("contracts"):
        for claim in log.claims:
            for domain in triage.domains(claim.text, profile.get("domain", "auto")):
                prompt = triage.PROFILES[domain][1]
                tasks[f"domain/{domain}/{claim.id}"] = dict(
                    instruction=prompt+" Cite scope and exceptions. If this check is irrelevant, explain "
                                "why in finding and return inapplicable. Use uncertain for missing evidence. Set access_only=true only when unavailable citation access is the sole limitation. Explain in finding.",
                    input=dict(assertion=claim.text, evidence=[e for e in network["edges"] if e["claim"]==claim.id]))
    # Study-type reporting checklist and Data/Code Availability tasks. These
    # are advisory questions, never numeric quality gates.
    if source_lines:
        import reporting, availability
        report_text = "\n".join(source_lines)
        reporting_report = reporting.audit(
            report_text, study_type=log.audit.get("study_type"),
            inapplicable=log.audit.get("reporting_inapplicable"),
        )
        if reporting_report["guideline_id"]:
            if "synthesis" in tasks:
                tasks["synthesis"]["input"]["reporting"] = reporting_report
                tasks["synthesis"]["instruction"] += (
                    " Reporting completeness is an author question, not a scientific weakness or score.")
            for row in reporting.tasks(
                report_text, study_type=log.audit.get("study_type"),
                inapplicable=log.audit.get("reporting_inapplicable"),
            ):
                key = row.pop("id")
                tasks[key] = dict(instruction=row.pop("instruction"), input=row.pop("input"))
                bindings[key] = fingerprint([reporting_report["guideline_id"], key, row["input"]])
        availability_report = availability.audit(source_lines)
        if "synthesis" in tasks:
            tasks["synthesis"]["input"]["availability"] = availability_report
            tasks["synthesis"]["instruction"] += (
                " Data/code availability statements are advisory: available-on-request is weak but not invalidity.")
        # Add explicit availability tasks when a statement is present so inline
        # questions are actionable; missing statements stay as advisory questions
        # in the synthesis input rather than forcing an extra required task.
        if availability_report["statement_present"]:
            for row in availability.tasks(source_lines):
                key = row.pop("id")
                payload = row.pop("input")
                tasks[key] = dict(instruction=row.pop("instruction"), input=payload)
                bindings[key] = fingerprint([key, payload])
    for page, observations in log.audit.get("panel_reads",{}).items():
        tasks["page/"+page]["input"]["initial_panel_reads"] = observations
    if log.audit.get("contracts"):
        for ref, rows in log.audit["literature"].items():
            for idx, row in enumerate(rows,1):
                if row.get("superseded") or row.get("relation") not in ("supports","contradicts"):
                    continue
                key = f"citation/{ref}/{idx}"
                tasks[key] = dict(instruction=(
                    "Read the cited passage in the full local source including adjacent text, exceptions "
                    "and negation. Check the edition, population and claim. Support only if the recorded "
                    "relation is warranted in context. Use uncertain when unavailable."),
                    input=dict(claim=log.get_claim(ref).text, citation=row))
                bindings[key] = fingerprint([ref,row])
    import dossier
    if pinned is None:
        for key,data in log.audit.get("dossiers",{}).items():
            stale = next(dossier.changed(root,key,data),None)
            if stale:
                raise ValueError(stale)
    dossier.add_tasks(log, tasks, bindings)
    contracts.tasks_for(log,tasks,bindings)
    missing.extend(contracts.coverage(log.audit,[c.id for c in log.claims]))
    more = {key for key, _, _, _ in extras}
    if pinned is None:
        prior = log.audit.get("host_review", {}).get("answers", {})
        pinned = {k for k in more if k in prior and prior[k]["status"] != "supported"}
    pinned = set(pinned) & more
    (weak, distinct, score), chosen = (pilot_cover if log._session else cover)(extras, budget, required=pinned)
    selected = {k: v for k, v in tasks.items() if k not in more or k in chosen}
    identity = [log.audit["source"], profile, budget, bindings, selected, missing,
                bool(log.audit.get("confidential")), log.audit.get("policy"),
                log.audit.get("literature"), log.audit.get("issue_ids")]
    if log.audit.get("rigorous"):
        identity.extend([log.audit.get("pdf"), log.audit.get("visuals"), log.audit.get("journal"),
                         log.audit.get("displays"), log.conference])
    if log._session:
        import review_scope, discovery
        discovery.extend(log,selected)
    if log._session or log.audit.get("contracts"):
        from screening import trace_index
        selected["synthesis"]["input"]["trace_index"] = trace_index(lines)
        selected["synthesis"]["instruction"] += (
            " Use the trace index as hints only. Compare definitions and aliases across methods, proofs and appendices."
            " Verify directional claims against intervention, comparator and ablations. Recalculate with units and rounding."
            " Trace citation qualifiers to the permitted edition. Reconcile every material panel reference with the rendered"
            " legend, axis, population and uncertainty. Separate style from validity. Explain which ambiguity or section"
            " imbalance impairs the central argument. Give authors the question to resolve and leave the paper unchanged.")
    if log._session:
        comparisons=discovery.literature(log)
        selected["synthesis"]["input"]["priority_checks"]=comparisons
        for ref,comparison in comparisons.items():
            selected[f"priority/{ref}"]=dict(input=comparison,
                instruction="Compare the closest dated work on contribution, population and method. Report the remaining advance, search coverage and limits. Keep post-cutoff work separate. Support a bounded assessment only. Later publications cannot refute priority.")
        selected["synthesis"]["instruction"]+=" Compare each claimed priority with the closest dated edition, distinguish later developments, and state search gaps. Missing coverage cannot establish firstness."
        from evidence_paths import source_uses
        from result_graph import panel_claims
        dossiers=log.audit.get("dossiers",{})
        selected["synthesis"]["input"]["shared_artifacts"]=source_uses(dossiers)
        selected["synthesis"]["input"]["panel_claims"]=panel_claims(dossiers)
        inv=review_scope.tasks(log,root)
        selected["synthesis"]["input"]["inventory_scope"]=inv
        opinions={k:v for k,v in log.audit.get("specialists",{}).items() if v["generation"]==log.audit.get("generation",0) and not v.get("superseded")}
        if opinions:
            selected["synthesis"]["input"]["specialists"]=opinions
            selected["synthesis"]["instruction"]+=" Resolve every specialist disagreement and explicitly assess agreement by assignment ID in resolutions. Include outcome (upheld, withdrawn or unresolved), reason, impact, line and exact quote for every opinion, even if the labels agree."
        selected["synthesis"]["input"]["rubric"]={k:log._permit[k] for k in
            ("venue","cycle","track","paper_type","scale","rules","checked")}
        selected["synthesis"]["input"]["scientific_checks"]=log.audit.get("science",{})
        selected["synthesis"]["instruction"] += (
            " Check each consequential sentence against original sources. Preserve contrary evidence. "
            "Separate source accuracy, arithmetic and inference. Verify primary scope, scientific "
            "necessity, uncertainty, diagram direction, legend, readability, novelty cutoff and coverage. "
            "Treat inaccessible evidence as unknown. Explain what changes the recommendation.")
        for task_id,task in selected.items():
            point=task_id.removeprefix("challenge/").split("/")[0]
            relevant = review_scope.dependencies(inv, point)
            if relevant and re.fullmatch(r"(S|W|RQ)\d+",point):
                task["source_versions"] = relevant
                task["instruction"] += " Return supplements keyed by source ID with digest, outcome (supports, changes, contradicts or excluded), reason, one-based line, exact quote and PDF page where applicable. For visual PDF evidence supply page, region and observation instead of text. Explain exclusions. For changes with supported status include a separate resolution explaining the revision or why the point still holds."
            if point in inv.get("absence",{}):
                task["absence_scope"]=inv["absence"][point]
                task["instruction"]+=" Verify the stated search scope against supplements and paraphrases. Distinguish no_hit from provider_failure or unavailable; an unknown count is not zero and provider failure cannot establish absence."
        revisions = log.audit.get("question_revisions", {})
        if revisions:
            selected["synthesis"]["input"]["reopened_questions"] = revisions
            for name, revision in revisions.items():
                if name in selected:
                    selected[name]["question_revision"] = revision
        identity.extend([log._session[0],log.audit.get("generation",0),log.audit.get("inventory",{})])
    for task in selected.values():
        task["instruction"] = guard(task.get("instruction", ""))
    signature = fingerprint(identity)
    previous = log.audit.get("host_review", {})
    hashes = {}
    reusable = []
    for key, task in selected.items():
        ref = key.split("/")[-1]
        # A new review request does not reset the dispute limit on unchanged evidence.
        # Adaptive hints and question revision metadata are not evidence.
        evidence_task = {k:v for k,v in task.items()
                         if k not in ("question_revision", "competing_passages", "premises")}
        hashes[key] = fingerprint([log.audit["source"], log.audit.get("pdf"), evidence_task, bindings.get(key),
                                   log.audit.get("dossiers",{}).get(ref),
                                   log.audit.get("literature",{}).get(ref)])
        if (not key.startswith(("page/","quantity/","challenge/","extract/")) and key != "synthesis"
                and key not in log.audit.get("question_revisions", {})
                and previous.get("hashes",{}).get(key) == hashes[key]
                and previous["answers"][key]["status"] == "supported"):
            reusable.append(key)
    blocked = {k for k,h in hashes.items() if previous.get("attempts",{}).get(k,0) >= 3
               and previous.get("hashes",{}).get(k) == h}
    return dict(plan=signature, budget=budget, hashes=hashes, reusable=sorted(reusable),
                blocked=sorted(blocked),
                pending=sorted(set(selected)-set(reusable)-blocked), utility=score, missing=missing, tasks=selected,
                confidential=bool(log.audit.get("confidential")),
                pinned=sorted(pinned), minimum_budgets=coverage_floor(extras, pinned),
                required_spend=sum(cost for key,cost,_,_ in extras if key in pinned),
                spent=sum(cost for key,cost,_,_ in extras if key in chosen and (not log._session or key not in pinned)),
                challenged_weaknesses=weak, challenged_points=distinct,
                eligible_points=len({point for _,_,_,point in extras}),
                deferred_extra_checks=sorted(more-set(chosen)))


def apply(log, root, path):
    return apply_packet(log, root, json.loads(path.read_text(encoding="utf-8")))


def apply_packet(log, root, reply):
    if not isinstance(reply, dict):
        raise ValueError("Expected a host review object")
    # Older public answer packets omitted this field. Never infer private approval.
    if reply.get("confidential", False) is not bool(log.audit.get("confidential")):
        raise ValueError("Host answer confidentiality mismatch. Copy the plan confidentiality flag.")
    name = reply.get("host")
    if not isinstance(name,str) or not name.strip() or len(name)>80 or not name.isprintable():
        raise ValueError("Supply a short host name")
    expected = plan(log, root, reply.get("budget"))
    if expected["missing"] or not expected["tasks"]:
        raise ValueError("Verify all references before recording host review")
    if expected["plan"] != reply.get("plan"):
        raise ValueError("Stale host review. Generate a new plan.")
    previous = log.audit.get("host_review")
    if not log._session and previous and previous["budget"] > expected["budget"]:
        raise ValueError("Cannot lower an active host review budget")
    rows = reply.get("answers")
    reuse = reply.get("reuse", [])
    if not isinstance(reuse,list) or any(not isinstance(k,str) or k not in expected["reusable"] for k in reuse):
        raise ValueError("Only reuse unchanged supported checks")
    if reuse:
        if (not previous or previous["host"] != name.strip() or not isinstance(rows,dict)
                or set(rows).intersection(reuse)):
            raise ValueError("Reuse requires the same host and disjoint answers")
        rows = {**rows, **{k:previous["answers"][k] for k in reuse}}
    if expected["blocked"] and isinstance(rows,dict):
        if set(rows).intersection(expected["blocked"]):
            raise ValueError("Round limit reached. Resolve disputed evidence before rechecking.")
        rows = {**rows, **{k:previous["answers"][k] for k in expected["blocked"]}}
    if not isinstance(rows,dict) or rows.keys()!=expected["tasks"].keys():
        raise ValueError("Answer every task in the current plan")
    if previous:
        for key, prior in previous["answers"].items():
            if key.startswith("challenge/") and prior["status"] != "supported" and key not in rows:
                if key.removeprefix("challenge/") in rows:
                    raise ValueError(f"Retain disputed {key} in the plan or withdraw its underlying point")
    answers = {}
    for key, row in rows.items():
        statuses = ("clear","issue","unclear") if key.startswith("page/") else ("supported","unsupported","uncertain")
        if key.startswith("domain/"):
            statuses = (*statuses, "inapplicable")
        if not isinstance(row,dict) or row.get("status") not in statuses:
            raise ValueError(f"Invalid status for {key}")
        finding = row.get("finding")
        if not isinstance(finding,str) or not finding.strip():
            raise ValueError(f"Explain the host finding for {key}")
        answers[key] = dict(status=row["status"], finding=finding.strip())
        if key.startswith("domain/") and row["status"]=="uncertain" and row.get("access_only") is True:
            answers[key]["access_only"] = True
        current = expected["tasks"][key]
        if current.get("source_versions"):
            import review_scope
            answers[key]["supplements"] = review_scope.assess_sources(root, current, row)
            if "images" not in log._permit["capabilities"] and any(
                    "region" in item for item in answers[key]["supplements"].values()):
                raise ValueError("Visual supplement review requires image capability")
        if key == "synthesis" and log._session:
            opinions = current["input"].get("specialists", {})
            # Identical labels need not mean the readers agree about scope.
            disputed = set(opinions)
            if disputed:
                import audit
                resolutions = row.get("resolutions")
                if not isinstance(resolutions, dict) or set(resolutions) != disputed:
                    raise ValueError("Resolve every specialist disagreement by assignment ID")
                lines = audit.source(log, root)
                for item in resolutions.values():
                    if (not isinstance(item, dict) or item.get("outcome") not in ("upheld","withdrawn","unresolved")
                            or not all(isinstance(item.get(k),str) and item[k].strip()
                                       for k in ("reason","impact","quote")) or type(item.get("line")) is not int):
                        raise ValueError("Provide a disposition, primary quote, reason and decision impact")
                    audit.quoted_span(lines,item["line"],item["quote"])
                answers[key]["resolutions"] = resolutions
        if key.startswith("priority/") and row["status"]=="supported":
            review=row.get("comparison")
            prior=current["input"]["prior"]
            if (not isinstance(review,dict) or any(not isinstance(review.get(field),str)
                or not review[field].strip() for field in ("advance","coverage","limitations"))):
                raise ValueError("Supply priority comparison, coverage and limitations")
            if prior:
                if type(review.get("closest"))!=int or review["closest"] not in {e["index"] for e in prior}:
                    raise ValueError("Select an eligible pre-cutoff edition")
            elif review.get("closest") is not None or review.get("limited") is not True:
                raise ValueError("No eligible prior edition. Acknowledge the limitation")
            answers[key]["comparison"]=review
        if key.startswith("resolve/"):
            import discovery
            answers[key].update(discovery.reconcile(log,root,current,row))
        if "countercheck" in current and row["status"] == "supported":
            reply_detail = row.get("rebuttal")
            if (not isinstance(reply_detail,dict) or reply_detail.get("outcome")!="sustained"
                    or any(not isinstance(reply_detail.get(k),str) or not reply_detail[k].strip()
                           for k in ("alternative","resolution"))):
                raise ValueError("Address the strongest rebuttal or withdraw the unsupported criticism")
            if current["countercheck"] and not any(
                    type(reply_detail.get("line")) is int and reply_detail["line"]==hit["line"]
                    and reply_detail.get("quote")==hit["quote"] for hit in current["countercheck"]):
                raise ValueError("Cite the competing passage exactly in the rebuttal")
            answers[key]["rebuttal"] = reply_detail
        if key.startswith("extract/") and row["status"] == "supported":
            block = expected["tasks"][key]["input"]
            spans = row.get("spans")
            if not isinstance(spans,list):
                raise ValueError("Supply a list of claim spans")
            for span in spans:
                if not isinstance(span,dict) or type(span.get("line")) is not int:
                    raise ValueError("Supply a numbered claim span")
                i = span["line"] - block["start"]
                quote = span.get("quote")
                if (not 0 <= i < len(block["lines"]) or not isinstance(quote,str)
                        or not quote.strip() or quote not in block["lines"][i]):
                    raise ValueError("Unmatched claim span")
                disposition = span.get("disposition")
                if disposition == "claim":
                    if not any(c.id == span.get("claim") for c in log.claims):
                        raise ValueError("Bind extracted span to a current claim ID")
                elif disposition not in ("evidence", "excluded") or not isinstance(span.get("reason"),str) or not span["reason"].strip():
                    raise ValueError("Resolve each extracted span as claim, evidence or excluded with reason")
            answers[key]["spans"] = spans
        if key.startswith("quantity/") and row["status"] == "supported":
            cited = row.get("sources")
            if (not isinstance(cited,list) or not cited or
                    any(ref not in current["input"]["eligible_sources"] for ref in cited) or
                    any(not isinstance(ref,str) or ref not in expected["tasks"] or
                        ref.startswith(("quantity/", "challenge/", "domain/", "extract/", "alternative/", "revision/", "obligation/")) or ref == "synthesis"
                        for ref in cited)):
                raise ValueError(f"Cite source task IDs in sources for {key}")
            answers[key]["sources"] = sorted(set(cited))
    attempts = {}
    previous = previous or {}
    for key, row in answers.items():
        if not key.startswith(contracts.DISPUTABLE):
            continue
        same = previous.get("hashes",{}).get(key) == expected["hashes"][key]
        count = previous.get("attempts",{}).get(key,0) if same else 0
        if count and row["status"] == "supported":
            raise ValueError("A disputed evidence map or clause requires new evidence")
        if row["status"] != "supported":
            attempts[key] = min(count + 1,3)
    log.audit["host_review"] = dict(hashes=expected["hashes"], attempts=attempts, host=name.strip(), budget=expected["budget"], plan=expected["plan"],
                                    answers=answers, pinned=expected["pinned"], deferred=expected["deferred_extra_checks"])


def issues(log, root):
    row = log.audit.get("host_review")
    if not row:
        if log.audit.get("rigorous"):
            yield "Complete host_review including the synthesis check before export"
        return
    current = plan(log, root, row["budget"], pinned=row.get("pinned", []))
    if current["plan"]!=row["plan"] or row["answers"].keys()!=current["tasks"].keys():
        yield "Stale host review. Repeat host_plan and host_review."
        return
    resolutions = row["answers"].get("synthesis",{}).get("resolutions",{})
    if any(r["outcome"] == "unresolved" for r in resolutions.values()) and not log.audit.get("decision",{}).get("abstain"):
        yield "Unresolved specialist disagreement requires abstention"
    source_lines = None
    for key, verdict in row["answers"].items():
        if key.startswith("page/"):
            page = key.split("/")[1]
            status = log.audit["visuals"].get(page,{}).get("status")
            if verdict["status"] == "clear" or (verdict["status"]=="issue" and status=="issue"):
                continue
        elif key.startswith("quantity/") and verdict["status"] == "supported":
            from constraints import grounded, located_quotes
            from audit import source
            allowed = current["tasks"][key]["input"]["eligible_sources"]
            if any(ref not in allowed for ref in verdict.get("sources",[])):
                yield f"Recheck source scope for {key}."
                continue
            anchors = [log.audit["checks"][ref]["evidence"]
                       for ref in verdict.get("sources",[]) if ref in log.audit["checks"]
                       and row["answers"].get(ref,{}).get("status")=="supported"]
            if source_lines is None:
                source_lines = source(log,root)
            quotes = located_quotes(source_lines,anchors)
            if not grounded(current["tasks"][key]["input"]["statement"],quotes,located=True):
                yield f"Recheck numeric evidence for {key}. Cite verified quotes containing each operand and unit."
            continue
        elif key.startswith("domain/") and verdict["status"] in ("inapplicable","uncertain"):
            if verdict["status"]=="inapplicable":
                continue
            from audit import access_limited
            claim = next((c for c in log.claims if c.id==key.split("/")[-1]),None)
            if (claim and log.audit.get("no_weakness") and log.audit.get("decision",{}).get("abstain")
                    and verdict.get("access_only") is True and access_limited(log,claim)):
                continue
        elif verdict["status"]=="supported":
            continue
        yield f"Host review unresolved for {key}. Reconcile evidence before export."
