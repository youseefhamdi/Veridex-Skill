"""Review packets for the current agent. No provider, key, SDK or network calls."""
import json
import re
import triage
from precision import challenges, specific, targets
import contracts
from pathlib import Path

from allocation import cover, coverage_floor, risk



def commands(sub):
    p = sub.add_parser("host_plan", help="Print blinded review tasks for the current AI host")
    p.add_argument("--budget", type=int, default=12, help="Work units for additional challenges only")
    p.add_argument("--output", type=Path, help="Create a new private plan file instead of printing evidence")
    p = sub.add_parser("host_review", help="Record the host agent's responses to the current plan")
    p.add_argument("--answers", required=True, type=Path)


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
        if profile and key.startswith(("W","RQ")) and list(targets(data["assertion"])):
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
                    input=dict(statement=sentence, field=field))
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
    if profile:
        for offset in range(0,len(lines),32):
            block = lines[offset:offset+32]
            if any(line.strip() for line in block):
                tasks[f"extract/{offset+1}"] = dict(
                    instruction="Read the block before the inventory. Recover implicit, negative and hedged "
                                "claims with exact quotes. Keep population, comparators and exceptions. "
                                "Distinguish background, method and evidence. Return spans as line/quote objects "
                                "or an empty list and explain omissions. Reconcile with the inventory before supporting.",
                    input=dict(start=offset+1, lines=block))
    if profile or log.audit.get("contracts"):
        for claim in log.claims:
            for domain,(pattern,prompt) in triage.PROFILES.items():
                selected_domain = profile.get("domain","auto")
                if selected_domain == domain or (selected_domain=="auto" and re.search(pattern,claim.text,re.I)):
                    tasks[f"domain/{domain}/{claim.id}"] = dict(
                        instruction=prompt+" Cite scope and exceptions. Assess whether the review handles "
                                    "this adequately. Abstain with uncertain if evidence is missing.",
                        input=dict(assertion=claim.text, evidence=[e for e in network["edges"] if e["claim"]==claim.id]))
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
    (weak, distinct, score), chosen = cover(extras, budget, required=pinned)
    selected = {k: v for k, v in tasks.items() if k not in more or k in chosen}
    identity = [log.audit["source"], profile, budget, bindings, selected, missing,
                bool(log.audit.get("confidential")), log.audit.get("policy"),
                log.audit.get("literature"), log.audit.get("issue_ids")]
    if log.audit.get("rigorous"):
        identity.extend([log.audit.get("pdf"), log.audit.get("visuals"), log.audit.get("journal"),
                         log.audit.get("displays"), log.conference])
    signature = fingerprint(identity)
    previous = log.audit.get("host_review", {})
    hashes = {}
    reusable = []
    for key, task in selected.items():
        ref = key.split("/")[-1]
        hashes[key] = fingerprint([log.audit["source"], log.audit.get("pdf"), task, bindings.get(key),
                                   log.audit.get("dossiers",{}).get(ref),
                                   log.audit.get("literature",{}).get(ref)])
        if (not key.startswith(("page/","quantity/","challenge/","extract/")) and key != "synthesis"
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
                spent=sum(cost for key,cost,_,_ in extras if key in chosen),
                challenged_weaknesses=weak, challenged_points=distinct,
                eligible_points=len({point for _,_,_,point in extras}),
                deferred_extra_checks=sorted(more-set(chosen)))


def apply(log, root, path):
    reply = json.loads(path.read_text(encoding="utf-8"))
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
    if previous and previous["budget"] > expected["budget"]:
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
        if not isinstance(row,dict) or row.get("status") not in statuses:
            raise ValueError(f"Invalid status for {key}")
        finding = row.get("finding")
        if not isinstance(finding,str) or not finding.strip():
            raise ValueError(f"Explain the host finding for {key}")
        answers[key] = dict(status=row["status"], finding=finding.strip())
        current = expected["tasks"][key]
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
            answers[key]["spans"] = spans
        if key.startswith("quantity/") and row["status"] == "supported":
            cited = row.get("sources")
            if (not isinstance(cited,list) or not cited or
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
    for key, verdict in row["answers"].items():
        if key.startswith("page/"):
            page = key.split("/")[1]
            status = log.audit["visuals"].get(page,{}).get("status")
            if verdict["status"] == "clear" or (verdict["status"]=="issue" and status=="issue"):
                continue
        elif key.startswith("quantity/") and verdict["status"] == "supported":
            from constraints import grounded
            quotes = [log.audit["checks"][ref]["evidence"].get("quote","")
                      for ref in verdict.get("sources",[]) if ref in log.audit["checks"]
                      and row["answers"].get(ref,{}).get("status")=="supported"]
            if not grounded(current["tasks"][key]["input"]["statement"],quotes):
                yield f"Recheck numeric evidence for {key}. Cite verified quotes containing each operand and unit."
            continue
        elif verdict["status"]=="supported":
            continue
        yield f"Host review unresolved for {key}. Reconcile evidence before export."
