"""Local, source-bound review checks. No manuscript is uploaded by this module."""
from hashlib import sha256
import json
from pathlib import Path
import re
import research_checks as research
import visual_evidence

from rating_scales import validate_score
import journals
import session_policy
import host_review
import dossier
import contracts

SECTIONS = {"S": "strengths", "W": "weaknesses", "RQ": "questions"}


def digest(data):
    return sha256(data).hexdigest()


def fingerprint(value):
    return digest(json.dumps(value, sort_keys=True, ensure_ascii=False).encode())


def required(text):
    if not text or not text.strip():
        raise ValueError("A nonempty observation is required")
    return text.strip()


def prepare(root, text, pdf=None, allow_search=False, *, pdf_data=None, page_texts=None):
    """Index all pages. Bind the render recipe to the original PDF without copying it."""
    state = dict(source=digest(text.encode()), displays={}, pages={}, visuals={}, spans=[], checks={},
                 literature={}, math={}, allow_search=allow_search, exports=[])
    if pdf:
        path = Path(pdf).resolve()
        if pdf_data is None:
            from text_guard import read_regular_bytes
            pdf_data = read_regular_bytes(path, 64 * 1024 * 1024)
        if page_texts is None:
            page_texts = extract_pages(pdf_data)
        state.update(pdf=digest(pdf_data), pdf_path=str(path))
        for n, body in enumerate(page_texts, 1):
            if not any(ch.isalnum() for ch in body):
                state.setdefault("textless_pages", []).append(n)
            targets = research.candidates(body)
            if targets:
                state["displays"][str(n)] = targets
            state["pages"][str(n)] = f"v1/{n}"
    elif not text.strip():
        raise ValueError("Empty manuscript")
    return state


def extract_pages(data):
    from pdf_guard import parse
    return parse(data)


def pdf_bytes(audit):
    path = Path(audit["pdf_path"])
    if audit.get("confidential"):
        session_policy.check_source(path)
    from text_guard import read_regular_bytes
    data = read_regular_bytes(path, 64 * 1024 * 1024)
    if not path.is_file() or digest(data) != audit["pdf"]:
        raise ValueError("Missing or changed source PDF. Restore the original file or reinitialize.")
    return data


def source(log, root):
    data = (root / "paper.md").read_bytes()
    if digest(data) != log.audit.get("source"):
        raise ValueError("Missing or changed source. Reinitialize from the original manuscript.")
    return data.decode().splitlines()


def image_path(root, page):
    path = root / "pages" / f"{int(page):04}.png"
    if path.parent.is_symlink() or path.is_symlink() or path.with_suffix(".sha256").is_symlink():
        raise ValueError("Do not use symlinks in the page cache")
    return path


def check_cache(log, root):
    if "pdf_path" in log.audit:
        pdf_bytes(log.audit)
    for page, identity in log.audit["pages"].items():
        path = image_path(root, page)
        if "pdf_path" in log.audit:
            if not path.exists():
                continue
            stamp = path.with_suffix(".sha256")
            identity = stamp.read_text() if stamp.is_file() else None
        if not path.is_file() or digest(path.read_bytes()) != identity:
            raise ValueError(f"Page {page} changed. Reinitialize.")


def image(log, root, page):
    """Materialize at most two page previews. Legacy sessions retain their original PNGs."""
    state = log.audit
    if str(page) not in state["pages"]:
        raise ValueError(f"Missing or invalid page {page}")
    path = image_path(root, page)
    if "pdf_path" not in state:
        if not path.is_file() or digest(path.read_bytes()) != state["pages"][str(page)]:
            raise ValueError(f"Page {page} changed. Reinitialize.")
        return path
    data = pdf_bytes(state)
    stamp = path.with_suffix(".sha256")
    if path.exists():
        if not stamp.is_file() or digest(path.read_bytes()) != stamp.read_text():
            raise ValueError(f"Page {page} changed. Reinitialize.")
        return path
    import base64
    from pdf_guard import parse
    folder = path.parent
    folder.mkdir(exist_ok=True)
    pixels = base64.b64decode(parse(data, "render", int(page)), validate=True)
    trim_cache(log, root, keep=1)
    stamp.write_text(digest(pixels))
    path.write_bytes(pixels)
    return path


def trim_cache(log, root, keep=0):
    """Evict generated previews only. Preserve legacy evidence and panel crops."""
    if "pdf_path" not in log.audit:
        return
    cached = []
    for p in (root / "pages").glob("*.png"):
        if not p.stem.isdigit() or str(int(p.stem)) not in log.audit["pages"]:
            continue
        if p == image_path(root, p.stem) and p.with_suffix(".sha256").is_file():
            cached.append(p)
    for previous in sorted(cached, key=lambda p: p.stat().st_mtime_ns, reverse=True)[keep:]:
        if digest(previous.read_bytes()) != previous.with_suffix(".sha256").read_text():
            raise ValueError(f"Page {int(previous.stem)} changed. Reinitialize.")
        previous.unlink()
        previous.with_suffix(".sha256").unlink()


def points(log):
    for prefix, field in SECTIONS.items():
        for i, item in enumerate(getattr(log.review_outline, field), 1):
            yield f"{prefix}{i}", item


def issue_ids(log):
    """Backfill old sessions without changing reviewer_memory or training data."""
    state = log.audit
    ids = state.setdefault("issue_ids", {})
    for name, _ in points(log):
        if name not in ids:
            state["issue_counter"] = state.get("issue_counter", 0) + 1
            ids[name] = f"I{state['issue_counter']}"
    return ids


def withdraw(log, name):
    items = dict(points(log))
    if name not in items:
        raise ValueError("Unknown point")
    state = log.audit
    ids = issue_ids(log)
    prefix = name.rstrip("0123456789")
    section = getattr(log.review_outline, SECTIONS[prefix])
    position = int(name[len(prefix):])
    previous = state.get("host_review", {})
    state.setdefault("withdrawn", []).append(dict(
        id=ids[name], point=items[name].model_dump(),
        disputes=[k for k, v in previous.get("answers", {}).items()
                  if k.startswith(("challenge/"+name+"/", name+"/")) and v["status"] != "supported"]))
    rename = {prefix+str(i): prefix+str(i-1) for i in range(position+1, len(section)+1)}
    section.pop(position-1)
    state["issue_ids"] = {rename.get(k, k): v for k, v in ids.items() if k != name}

    def remap(key):
        tag = "challenge/" if key.startswith("challenge/") else ""
        point, sep, ref = key[len(tag):].partition("/")
        if point == name:
            return None
        return tag + rename.get(point, point) + sep + ref

    def updated(table):
        return {new: value for key, value in table.items() if (new := remap(key)) is not None}

    # All survivors retain the same item and reference. Never transfer a stale binding.
    from point_refs import affected_task
    changed = {name, *rename}
    for key in list(state.get("question_revisions", {})):
        if affected_task(key, changed):
            del state["question_revisions"][key]
    for opinion in state.get("specialists", {}).values():
        if affected_task(opinion["question"], changed):
            opinion["superseded"] = True
    state["checks"] = updated(state["checks"])
    if "inventory" in state:
        state["inventory"]["absence"]=updated(state["inventory"]["absence"])
        inv = state["inventory"]
        inv["exclusions"] = updated(inv.get("exclusions", {}))
        for field in ("reopened", "inventory_rechecks"):
            state[field] = [new for k in state.get(field, []) if (new := remap(k))]
    state.pop("proofread", None)
    current, entries = dict(points(log)), records(log)
    for key, row in list(state["checks"].items()):
        point, ref = key.split("/")
        if (point not in current or ref not in refs(current[point]) or ref not in entries or
                row.get("binding") != check_binding(log, current[point], entries[ref])):
            del state["checks"][key]
    if "second_pass" in state:
        state["second_pass"] = updated(state["second_pass"])
    if previous:
        for field in ("answers", "hashes", "attempts"):
            previous[field] = updated(previous.get(field, {}))
        previous["pinned"] = [new for k in previous.get("pinned", []) if (new := remap(k))]
        previous["plan"] = None  # Fresh synthesis is mandatory even after pure renumbering.
    state.pop("decision", None)
    state.pop("journal", None)
    state.pop("no_weakness", None)


def records(log):
    return {item.id: item for group in (log.claims, log.questions, log.notes) for item in group}


def refs(item):
    return item.related_claims + item.related_questions + item.related_notes


def terms(text):
    return set(re.findall(r"\w{3,}|\d+(?:\.\d+)?", text.casefold())) - set(
        "the and for with this that are from was paper study authors their has have results proposed method methods approach model our system using based shows".split())


def quoted_span(lines, line, quote):
    if not line or not 1 <= line <= len(lines):
        raise ValueError("Supply a valid --line and --quote")
    quote = required(quote)
    start = line - 1
    span = research.normalized(" ".join(lines[start:start + len(quote.splitlines())]))
    position = span.find(research.normalized(quote))
    if position < 0 or position >= len(research.normalized(lines[start])):
        raise ValueError("Quote does not match the indicated manuscript lines")
    return dict(line=line, quote=quote)


def premises(item):
    return [part.strip() for part in re.split(r"[;؛]", item.text) if part.strip()]


def anchor(log, root, args, lines):
    evidence = {}
    if args.page is not None or args.region is not None:
        if args.page is None:
            raise ValueError("Supply --page with --region")
        image(log, root, args.page)
        visual = log.audit["visuals"].get(str(args.page))
        if not visual or visual["status"] == "unclear":
            raise ValueError("Inspect and resolve the page first")
        evidence.update(page=args.page, observation=visual["finding"], region=required(args.region))
    if args.display_label is not None or args.display_panel is not None:
        visual_evidence.bind(log.audit, evidence, required(args.display_label), args.display_panel)
    if args.line is not None or args.quote is not None:
        evidence.update(quoted_span(lines, args.line, args.quote))
    if not evidence:
        raise ValueError("Supply --line and --quote, --page and --region, or both")
    return evidence


def check_binding(log, item, entry):
    # Version the gate so old supported verdicts cannot silently bypass new checks.
    parts = ["premise-v3", item.model_dump(), entry.model_dump(), log.audit["math"].get(entry.id)]
    if entry.id in log.audit.get("science", {}):
        parts.append(log.audit["science"][entry.id])
    if entry.id in log.audit.get("dossiers", {}):
        parts.append(log.audit["dossiers"][entry.id])
    return fingerprint(parts)


def check(log, root, args, lines):
    item = dict(points(log)).get(args.point)
    entry = records(log).get(args.ref)
    if not item or not entry or args.ref not in refs(item):
        raise ValueError("Unknown point or unrelated evidence ID")
    parts = premises(item)
    if len(parts) > 1 and args.premise is None:
        raise ValueError("Select a premise with --premise N for each clause or split the outline point")
    if args.premise is not None and not 1 <= args.premise <= len(parts):
        raise ValueError("Invalid premise. Number clauses from 1.")
    assertion = parts[args.premise - 1] if args.premise else item.text
    evidence = anchor(log, root, args, lines)
    if args.counter_line is not None or args.counter_quote is not None:
        evidence["counter"] = quoted_span(lines, args.counter_line, args.counter_quote)
    excerpt = " ".join(evidence.get(k, "") for k in ("quote", "observation"))
    record = " ".join(filter(None, [getattr(entry, name, None) for name in
                                     ("text", "question", "answer", "verifier_reason")]))
    # A conservative relevance screen, never a substitute for entailment review.
    if not terms(excerpt) & terms(record) or not terms(assertion) & (terms(record) | terms(excerpt)):
        raise ValueError("No shared evidence terms. Cite the concrete source finding in both records.")
    if args.verdict == "supported":
        if args.point.startswith(("W","RQ")):
            from precision import challenges as counters
            hits = counters(assertion, lines)
            counter = evidence.get("counter", {})
            if hits and not any(counter.get("line")==hit["line"] and
                                hit["quote"].strip() in counter.get("quote","") for hit in hits):
                raise ValueError("Review possible counterevidence with challenge, then cite it with "
                                 "--counter-line and --counter-quote, narrow the criticism or abstain")
        critique = log.audit.get("dossiers", {}).get(args.ref, {}).get("record", {}).get("critique")
        if critique and args.point.startswith(("W", "RQ")):
            if critique["outcome"] == "answered" or (args.point.startswith("W") and critique["outcome"] == "uncertain"):
                raise ValueError("Withdraw answered objections and keep uncertain criticisms as open questions")
        research.check_assertions(assertion, evidence.get("quote") or excerpt,
                                  log.audit["math"].get(args.ref, {}))
        # Require direct evidence for scope assertions even when a generic
        # experimental term overlaps. Do not infer scale from author language.
        scope = (
            (r"multi[- ]?cent(?:er|re)|متعدد[ة]? المراكز", r"multi[- ]?cent(?:er|re)|multiple (?:sites|centers|centres)|متعدد[ة]? المراكز"),
            (r"randomi[sz]ed|عشوائي", r"randomi[sz]|عشوائي"),
            (r"double[- ]blind|مزدوج[ة]? التعمية", r"double[- ]blind|مزدوج[ة]? التعمية"),
            (r"clinical trial|تجربة سريرية", r"clinical trial|تجربة سريرية"),
            (r"large[- ](?:scale|cohort|sample|trial|study)|عينة كبيرة", r"large|\d{3,}|كبيرة"),
        )
        for pattern, support in scope:
            if re.search(pattern, assertion, re.I) and not re.search(support, excerpt, re.I):
                raise ValueError("Scope assertion lacks direct evidence in the cited passage")
    key = f"{args.point}/{args.ref}"
    log.audit["checks"][key] = dict(evidence=evidence, premise=args.premise,
        assertion=assertion, rationale=required(args.rationale),
        challenge=required(args.challenge), verdict=args.verdict,
        binding=check_binding(log, item, entry))


def missing_ranges(lines, spans):
    missing = {i for i, line in enumerate(lines, 1) if line.strip()}
    for start, end in spans:
        missing.difference_update(range(start, end + 1))
    ranges = []
    for n in sorted(missing):
        if ranges and ranges[-1][1] == n - 1:
            ranges[-1][1] = n
        else:
            ranges.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges)


def journal_binding(log, names):
    items = dict(points(log))
    if not names or any(n not in items for n in names):
        raise ValueError("Reference existing outline points, e.g. --points S1 W1")
    return fingerprint([journals.JOURNALS[log.conference], [
        [items[n].model_dump(), [log.audit["checks"].get(f"{n}/{r}") for r in refs(items[n])]]
        for n in names]])


def decision_key(log):
    data = log.model_dump(exclude={"audit"})
    return fingerprint([data, {k: v for k, v in log.audit.items() if k not in ("decision", "exports", "spans", "proofread", "step_operations")}])


def manuscript_complete(log, claim):
    record = log.audit.get("dossiers", {}).get(claim.id, {}).get("record", {})
    critique = record.get("critique", {})
    if critique.get("outcome") in ("uncertain","sustained") or any(
            critique.get("absence", {}).get(k)=="unavailable" for k in ("appendix","supplement")):
        return False
    if any(s.get("relation") in ("unavailable","contradicts","narrows") for s in record.get("sections",[])):
        return False
    if dossier.panel_gap(record,claim.status) or any(f.get("support")=="contradiction" for f in record.get("figures",[])):
        return False
    return True


def access_limited(log, claim):
    rows = [r for r in log.audit["literature"].get(claim.id, []) if not r.get("superseded")]
    if not manuscript_complete(log,claim):
        return False
    return (claim.status == "weak" and claim.type.casefold() == "citation"
            and bool(rows) and all(r.get("unavailable") in ("source","edition","passage") for r in rows)
            and all(re.fullmatch(r"clauses/\d+ unavailable",c) for c in
                    log.audit.get("dossiers", {}).get(claim.id, {}).get("concerns", [])))


def clean_scope(log):
    return all(manuscript_complete(log,c) if c.status=="supported" else access_limited(log,c) for c in log.claims)


def issues(log, root):
    import arithmetic
    import science
    lines = source(log, root)
    audit, outline = log.audit, log.review_outline
    errors = []
    errors.extend(contracts.coverage(audit,[c.id for c in log.claims]))
    errors.extend(arithmetic.issues(log, points(log)))
    missing = missing_ranges(lines, audit["spans"])
    if audit.get("incomplete_latex") or any(
            "% [review_cli] file not found:" in line or "% [review_cli] max include depth" in line
            for line in lines):
        errors.append("Incomplete LaTeX source. Supply missing files or initialize from the compiled PDF.")
    if missing:
        errors.append("Unread lines: " + missing)
    errors.extend(host_review.issues(log, root))
    errors.extend(visual_evidence.privacy_issues(audit))
    if audit.get("inventory"):
        import review_scope
        errors.extend(review_scope.absence_issues(log))
    second = audit.get("second_pass")
    if second is not None:
        from second_pass import page_binding, point_binding, challenge_binding, high_risk
    check_cache(log, root)
    for page in audit["pages"]:
        errors.extend(research.display_issues(audit, page))
        if second is not None:
            result = second.get(f"page/{page}", {})
            if result.get("binding") != page_binding(audit, page) or result.get("status") not in ("issue", "clear"):
                errors.append(f"Complete second pass on page {page}")
            elif result.get("model_match") == "mismatch":
                errors.append(f"Second pass model mismatch for page/{page}")
            elif result["status"] == "issue" and audit["visuals"].get(page, {}).get("status") != "issue":
                errors.append(f"Reconcile visual discrepancy on page {page} with an issue note")
        if audit["visuals"].get(page, {}).get("status") not in ("clear", "issue"):
            errors.append(f"Inspect page {page}")
    if not log.claims:
        errors.append("Record and investigate the central claim")
    for c in log.claims:
        if c.status == "to_be_verified" or not (c.verifier_reason or "").strip():
            errors.append(f"Unverified {c.id}")
        work = audit["literature"].get(c.id, [])
        if c.type.casefold() in ("novelty", "priority", "baseline", "citation"):
            errors.extend(research.literature_issues(c, work))
        else:
            errors.extend(research.source_issues(c, work))
        analyses = audit.get("science", {}).get(c.id, {})
        errors.extend(science.issues(c, analyses, private_root=root if audit.get("confidential") else None))
        if c.id in audit.get("dossiers", {}):
            errors.extend(dossier.issues(root, c, audit["dossiers"][c.id]))
        if audit.get("rigorous") and c.status == "supported":
            for name, analysis in analyses.items():
                if analysis["kind"] == "comparison" and analysis.get("comparability") != "matched":
                    errors.append(f"Supply matched operand contexts for {c.id}/{name}")
        if c.type.casefold() in ("theoretical", "proof", "math", "numerical", "equation", "empirical"):
            kinds = {"identity"} if c.type.casefold() in ("proof", "theoretical", "equation") else {"paired", "comparison", "inference"}
            if c.id not in audit["math"] and not any(row["kind"] in kinds for row in analyses.values()):
                errors.append(f"Audit calculations or proof for {c.id}")
    for q in log.questions:
        log._validate_evidence_tags(q.related_claims, [], [])
        if q.status != "resolved" or not (q.answer or "").strip():
            errors.append(f"Unresolved {q.id}")
    exception = audit.get("no_weakness")
    if exception and (outline.weaknesses or not audit.get("contracts") or
                      not clean_scope(log)):
        errors.append("Reassess the no-weakness declaration after addressing unresolved claims")
    if not (outline.summary or "").strip() or not outline.strengths or not (outline.weaknesses or exception):
        errors.append("Summary, strengths and weaknesses required")
    if outline.conference != log.conference:
        errors.append("Conference and rating scale disagree")
    if outline.overall_score is not None:
        validate_score(outline.overall_score, log.conference)
    entries = records(log)
    stale = set(visual_evidence.stale(audit))
    for name, item in points(log):
        log._validate_evidence_tags(item.related_claims, item.related_questions, item.related_notes)
        if not refs(item) or not item.text.strip():
            errors.append(f"Empty or unreferenced {name}")
        if name.startswith(("W","RQ")):
            from triage import packet
            ballot = audit.get("adjudications",{}).get(packet(log,name)["item"])
            if ballot and not ballot["sustained"]:
                errors.append(f"Expert dispute for {name}. Revise or remove this point.")
        selected = set()
        for ref in refs(item):
            key = f"{name}/{ref}"
            row = audit["checks"].get(key, {})
            if key in stale or row.get("verdict") != "supported" or row.get("binding") != check_binding(log, item, entries[ref]):
                errors.append(f"Verify {key}")
            elif row.get("premise"):
                selected.add(row["premise"])
            if second is not None:
                independent = second.get(key, {})
                if independent.get("binding") != point_binding(row) or independent.get("status") != "supported":
                    errors.append(f"Second pass unresolved for {key}. Recheck evidence or remove the point.")
                elif independent.get("model_match") == "mismatch":
                    errors.append(f"Second pass model mismatch for {key}")
                if audit.get("adaptive") and high_risk(key, row):
                    extra = second.get("challenge/" + key, {})
                    if extra.get("binding") != challenge_binding(row) or extra.get("status") != "supported":
                        errors.append(f"Independent challenge unresolved for {key}. Reassess the assertion.")
                    elif extra.get("model_match") == "mismatch":
                        errors.append(f"Second pass model mismatch for challenge/{key}")
        if len(premises(item)) > 1:
            for index in range(1, len(premises(item)) + 1):
                if index not in selected:
                    errors.append(f"Verify {name} premise {index} with its own reference or split the point")
    decision = audit.get("decision", {})
    if exception and any(access_limited(log, c) for c in log.claims) and not decision.get("abstain"):
        errors.append("Abstain when a scoped no-weakness review has unresolved citation access")
    if log._session and decision and not decision.get("abstain") and not decision.get("impacts"):
        errors.append("Reconcile material impacts or abstain")
    if decision.get("binding") != decision_key(log):
        errors.append("Record a fresh decision after all revisions")
    if log.conference in journals.JOURNALS:
        for criterion in journals.CRITERIA:
            row = audit.get("journal", {}).get(criterion, {})
            try:
                current = journal_binding(log, row.get("points", []))
            except ValueError:
                current = None
            if not current or row.get("binding") != current or not row.get("finding", "").strip():
                errors.append(f"Complete journal_check {criterion} after verifying its points")
        errors.extend(journals.decision_errors(log.conference, decision))
    elif outline.overall_score is None and not decision.get("abstain"):
        errors.append("Set a score or explicitly abstain")
    steps = root / "steps.jsonl"
    if log._session:
        from review_queue import ACTIVE
        import discovery
        if "blind-review" in log._permit["capabilities"] and not discovery.active(log):
            errors.append("Complete a source-only discovery reading for this generation")
        if any(row["state"] in ACTIVE for row in log._queue.values()):
            errors.append("Complete or cancel pending assignment")
        rows=log._steps
    else:
        rows = [json.loads(line) for line in steps.read_text().splitlines() if line.strip()] if steps.is_file() else []
    if not rows or any(row.get("step") != i or not all(str(row.get(k) or "").strip()
                       for k in ("target", "why", "action", "found")) for i, row in enumerate(rows, 1)):
        errors.append("Record the investigation with step")
    return errors


def report(log, root, include_evidence):
    errors = issues(log, root)
    if errors:
        raise ValueError("\n".join(errors))
    audit = log.audit
    d = audit["decision"]
    lines = ["", "## Review checks", "", f"Confidence: {d['confidence']}",
             ("Abstained" if d["abstain"] else "Rating rationale") + " — " + d["reason"],
             f"Visual inspection: {len(audit['pages'])} pages" if audit["pages"] else
             "Text only. No rendered PDF was inspected."]
    if audit.get("no_weakness"):
        for c in log.claims:
            if access_limited(log, c):
                lines.append(f"Citation access limited for {c.id}. Its validity remains undetermined.")
        lines.append("No substantiated weakness identified within the reviewed scope. " + audit["no_weakness"])
    if log.conference in journals.JOURNALS:
        lines = journals.render(log, include_evidence) + lines
    if audit.get("confidential"):
        lines.append("Confidential review. Evidence and observations retained in the private session.")
        return "\n".join(lines) + "\n"
    for page in audit["pages"]:
        for label, row in audit.get("displays", {}).get(page, {}).items():
            if include_evidence and row.get("box"):
                claim = row["claim"]
                lines.append(f"- Page {page}, {label} {row['box']} · L{claim['line']} — {claim['quote']} · {row['status']} — {row['finding']}")
            elif row["status"] == "conflict":
                lines.append(f"- Page {page}, {label} — {row['finding']}")
        v = audit["visuals"][page]
        if v["status"] == "issue":
            lines.append(f"- Page {page} — {v['finding']}")
    if include_evidence:
        for key, record in audit.get("dossiers", {}).items():
            lines.extend(dossier.render(key, record))
    if "host_review" in audit:
        host = audit["host_review"]
        lines.append(f"Host review by {host['host']} · {len(host['answers'])} checks · {len(host['deferred'])} optional challenges deferred")
    if "second_pass" in audit:
        lines.append("Second opinion: GPT-6.3 Astra reviewed the available pages and cited evidence.")
        if audit.get("adaptive"):
            lines.append("Higher-risk assertions also received a separate challenge from the same model.")
    if include_evidence:
        for key, row in audit["checks"].items():
            evidence = row["evidence"]
            locations = []
            if "line" in evidence:
                locations.append(f"L{evidence['line']} — {evidence['quote']}")
            if "page" in evidence:
                locations.append(f"p. {evidence['page']} ({evidence['region']}) — {evidence['observation']}")
            if "display_label" in evidence:
                target = evidence["display_label"]
                if "display_panel" in evidence:
                    target += f" panel {evidence['display_panel']} (run {evidence['display_run']})"
                locations.append(f"{target} · version {evidence['display_version'][:12]}")
            if row.get("premise"):
                locations.insert(0, f"Premise {row['premise']} — {row['assertion']}")
            if "counter" in evidence:
                counter = evidence["counter"]
                locations.append(f"Counterevidence L{counter['line']} — {counter['quote']}")
            location = " + ".join(locations)
            lines.append(f"- {key} · {location} · {row['rationale']} · Countercheck: {row['challenge']}")
    for key, work in audit["literature"].items():
        for w in work:
            if w.get("superseded"):
                continue
            lines.append(f"- {key} · {w.get('url') or ('Local source' if w.get('sha256') else 'External verification unavailable')} · {research.describe_work(w)} · {w['comparison']}")
    for claim, checks in audit.get("science", {}).items():
        for name, row in checks.items():
            lines.append(f"- {claim}/{name} · {row['status']} · {row['finding']}")
            if include_evidence:
                anchor = row["evidence"]
                if "operands" in anchor:
                    for index, cell in enumerate(anchor["operands"], 1):
                        lines.append(f"  - Operand {index} · L{cell['line']} — {cell['quote']}")
                else:
                    lines.append(f"  - L{anchor['line']} — {anchor['quote']}")
                if row["files"]:
                    lines.append(f"  - Declared commit {row['inputs']['commit']}")
                    lines.extend(f"  - {k} SHA-256 {info['sha256']}" for k, info in row["files"].items())
    for key, row in audit["math"].items():
        lines.append(f"- {key} · {row['finding']}")
    return "\n".join(lines) + "\n"


def commands(sub):
    research.add_commands(sub)
    sub.add_parser("receipt", help="Output counts only, without manuscript text, filenames or judgments")
    p = sub.add_parser("ready", help="Check blockers and expected privacy and verification modes")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--public", action="store_true")
    mode.add_argument("--confidential", action="store_true")
    p.add_argument("--contracts", action="store_true")
    sub.add_parser("citations", help="Group references by identifier and edition")
    sweep = sub.add_parser("retraction_sweep", help="Dry-run or opt-in check a DOI list for retraction notices")
    sweep.add_argument("--list", dest="list_file", type=Path, required=True)
    sweep.add_argument("--dry-run", action="store_true")
    sweep.add_argument("--allow-network", action="store_true")
    sub.add_parser("retention", help="Count retained session files and backups without names")
    import semantic
    semantic.commands(sub)
    reason=sub.add_parser("reason",help="Check recorded criticisms and scan manuscript results")
    import astra_review
    astra_review.options(reason)
    reason.add_argument("--cuda-axes",type=Path,help="Trusted CUDA projection executable")
    reason.add_argument("--plot-axes",choices=("cpu","cuda"),help="Locate possible axes in figure crops")
    reason.add_argument("--visuals",action="store_true",help="Extract table grids, captions and drawing regions")
    reason.set_defaults(ocr=False)
    reason.add_argument("--device",choices=("cpu","cuda"),default="cpu")
    host_review.commands(sub)
    p = sub.add_parser("dossier", help="Bind local evidence and revision records to a claim")
    p.add_argument("claim")
    p.add_argument("--record", required=True, type=Path)
    p = sub.add_parser("second_pass", help="Optional paid review of pages and citations via OpenAI")
    p.add_argument("--adaptive", action="store_true", help="Also challenge high-risk assertions separately")
    sub.add_parser("verification_usage", help="Summarize model attempts, tokens and reuse without network access")
    plan = sub.add_parser("verification_plan", help="Preview second-pass requests without upload")
    plan.add_argument("--adaptive", action="store_true")
    p.add_argument("--allow-upload", required=True, action="store_true",
                   help="Authorize sending pages, excerpts and review records to OpenAI")
    p = sub.add_parser("screen_exclude", help="Record or undo an advisory candidate exclusion")
    p.add_argument("candidate")
    action = p.add_mutually_exclusive_group(required=True)
    action.add_argument("--reason")
    action.add_argument("--undo", action="store_true")
    p = sub.add_parser("no_weakness", help="Explain an absence of supported criticism in a full review")
    p.add_argument("--reason", required=True)
    from triage import PROFILES
    p = sub.add_parser("ballot", help="Print a blinded review item without host decisions")
    p.add_argument("point")
    p = sub.add_parser("adjudicate", help="Check two independent ballots for one item")
    p.add_argument("point")
    p.add_argument("--record", type=Path, required=True)
    sub.add_parser("graph", help="Inspect claim evidence and competing relations")
    p = sub.add_parser("challenge", help="Find competing passages for an outline point")
    p.add_argument("point")
    p = sub.add_parser("profile", help="Configure domain checks and optional adaptive challenge allocation")
    p.add_argument("--abstract", action="store_true", help="English biomedical abstract only, one sentence per line")
    p.add_argument("--domain", choices=["auto",*PROFILES], default="auto")
    p.add_argument("--study-type", help="Reporting guideline study type, e.g. rct, cohort, systematic_review, ml_benchmark")
    p.add_argument("--adaptive", action="store_true")
    p = sub.add_parser("screen", help="Show local claim candidates and advisory TeX checks")
    p.add_argument("--source-only", action="store_true", help="Read source blocks without screening hints")
    p.add_argument("--abstract",action="store_true",help="Score a biomedical abstract, one sentence per line")
    p.add_argument("--reference",action="store_true",help="Show experimental English validation frequencies")
    sub.add_parser("audit", help="List missing checks and point IDs")
    p = sub.add_parser("read", help="Display numbered source lines and record coverage")
    p.add_argument("start", type=int)
    p.add_argument("end", type=int)
    p = sub.add_parser("visual", help="Locate a PNG or record its inspection")
    p.add_argument("page", type=int)
    p.add_argument("--status", choices=["clear", "issue", "unclear"])
    p.add_argument("--finding")
    p = sub.add_parser("verify", help="Challenge one point against one cited source")
    p.add_argument("point")
    p.add_argument("ref")
    p.add_argument("--line", type=int)
    p.add_argument("--quote")
    p.add_argument("--premise", type=int, help="One-based clause number in a semicolon-separated point")
    p.add_argument("--counter-line", type=int, help="Start line of a competing passage")
    p.add_argument("--counter-quote", help="Exact competing passage to address in --challenge")
    p.add_argument("--page", type=int)
    p.add_argument("--region")
    p.add_argument("--display-label", help="Bind to a resolved display on this page")
    p.add_argument("--display-panel", help="Exact recorded panel ID on the named display")
    p.add_argument("--challenge", required=True)
    p.add_argument("--rationale", required=True)
    p.add_argument("--verdict", choices=["supported", "unsupported", "uncertain"], required=True)
    p = sub.add_parser("remove", help="Withdraw an outline point and recheck affected numbering")
    p.add_argument("point")
    p = sub.add_parser("literature", help="Record a primary source or an explicit limitation")
    p.add_argument("claim")
    p.add_argument("--query")
    p.add_argument("--url")
    p.add_argument("--passage")
    p.add_argument("--comparison", required=True)
    research.literature_options(p)
    p = sub.add_parser("science", help="Check source-linked arithmetic, algebra or paired experimental outputs")
    p.add_argument("claim")
    p.add_argument("--record", type=Path, required=True)
    p = sub.add_parser("math", help="Record proof checks or recompute a numeric comparison")
    p.add_argument("claim")
    p.add_argument("--finding", required=True)
    p.add_argument("--operation", choices=["ratio", "difference", "percent"])
    p.add_argument("--values", nargs=2)
    p = sub.add_parser("journal_check", help="Apply a journal criterion to verified outline points")
    p.add_argument("criterion", choices=journals.CRITERIA)
    p.add_argument("--finding", required=True)
    p.add_argument("--points", nargs="+", required=True)
    p = sub.add_parser("decision", help="Justify a score, journal recommendation or abstention")
    p.add_argument("--recommendation", choices=journals.LABELS)
    p.add_argument("--weakness", help="Verified weakness ID addressed by the revision")
    p.add_argument("--acceptance", help="Observable condition for resolving the weakness")
    p.add_argument("--effort", choices=["clarification", "analysis", "experiment"])
    p.add_argument("--alternative", help="Why a smaller change would be insufficient")
    p.add_argument("--optional", help="Nonessential suggestion")
    p.add_argument("--revision", help="Requested changes and verification criteria")
    p.add_argument("--confidence", required=True, choices=["low", "medium", "high"])
    p.add_argument("--reason", required=True)
    p.add_argument("--impacts", type=Path, help="Current pilot assessment file for scoring")
    p.add_argument("--abstain", action="store_true")


def run(log, root, args):
    audit = log.audit
    lines = source(log, root)
    cmd = args.command
    if cmd == "retention":
        print(json.dumps(session_policy.retention(root)))
        return False
    if audit.get("confidential"):
        if cmd in ("science", "dossier", "host_review","adjudicate"):
            session_policy.check_file(root, args.answers if cmd == "host_review" else args.record)
        if cmd == "host_plan" and args.output:
            session_policy.check_file(root, args.output, new=True)
    if cmd == "citations":
        print(json.dumps(research.citation_inventory(audit)))
        return False
    if cmd == "retraction_sweep":
        path = args.list_file
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
            raise ValueError("Use a regular DOI list up to 1 MiB")
        dois = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
        if not args.dry_run:
            if not args.allow_network or audit.get("confidential") or not audit.get("allow_search"):
                raise ValueError("Use --dry-run or --allow-network in a search-enabled non-confidential session")
        print(json.dumps(research.retraction_sweep(dois, dry_run=not args.allow_network or args.dry_run)))
        return False
    if cmd == "screen_exclude":
        from screening import scan
        screen = scan(log, lines)
        candidates = screen["candidates"] + screen["secondary"]
        if args.candidate not in {row["id"] for row in candidates}:
            raise ValueError("Unknown candidate in this session")
        exclusions = audit.setdefault("screen_exclusions", {})
        if args.undo:
            exclusions.pop(args.candidate, None)
        else:
            exclusions[args.candidate] = required(args.reason)
        return True
    if cmd == "no_weakness":
        if (not audit.get("contracts") or log.review_outline.weaknesses or not log.claims
                or not clean_scope(log)):
            raise ValueError("Requires a contract review with supported claims and no listed weaknesses")
        audit["no_weakness"] = required(args.reason)
        return True
    if cmd == "ballot":
        from triage import packet
        print(json.dumps(packet(log,args.point),ensure_ascii=False))
        return False
    if cmd == "adjudicate":
        from triage import adjudicate
        result = adjudicate(log,args.point,json.loads(args.record.read_text()),lines)
        ledger = audit.setdefault("adjudications",{})
        if result["item"] in ledger:
            raise ValueError("Already adjudicated. Revise or remove a disputed point.")
        ledger[result["item"]] = result
        return True
    if cmd == "reason":
        from astra_review import dispatch
        doc=dict(paper=audit["source"],lines=lines,
                 comments={k:item.text for k,item in points(log) if k.startswith(("W","RQ"))})
        if args.cloud or args.panel or args.deep or args.embed or args.nli or args.rerank or args.rust_index or args.native_evidence:
            doc["comments"].update({c.id:c.text for c in log.claims})
        if audit.get("confidential"):
            for file in [args.cloud_queries,args.cloud_answers,args.astra_answers,args.astra_counter,args.astra_referee,*(args.reviews or ())]:
                if file:
                    session_policy.check_file(root,file)
        if args.cloud:
            args._confidential = bool(audit.get("confidential"))
            doc["_pdf"] = audit.get("pdf")
            doc["_pages"] = len(audit.get("pages",{}))
        if audit.get("pdf") and not args.astra_plan:
            from numeric_evidence import pdf_layout
            doc["_layout"] = pdf_layout(pdf_bytes(audit), lines)
        if bool(args.cuda_axes)!=(args.plot_axes=="cuda"):
            raise ValueError("Use --plot-axes cuda together with --cuda-axes PATH")
        if (args.visuals or args.ocr or args.plot_axes) and (not audit.get("pdf") or args.panel or args.astra_plan):
            raise ValueError("Visual inspection requires a PDF and a separate local reason pass")
        result = dispatch([doc],args)
        if args.deep and not doc["comments"]:
            result["next_step"]="Record central claims or reviewer questions to run clause checks."
        if args.visuals or args.ocr or args.plot_axes:
            from scientific import inspect_pdf
            result["visuals"] = inspect_pdf(pdf_bytes(audit),args.ocr,args.native_evidence,args.plot_axes,args.cuda_axes)
        print(json.dumps(result,ensure_ascii=False))
        return False
    if cmd == "semantic":
        from semantic import evaluate
        doc=dict(paper=audit["source"],lines=lines,
                 comments={k:item.text for k,item in points(log) if k.startswith(("W","RQ"))})
        print(json.dumps(evaluate([doc],args.limit,args.model,args.device,args.strategy),ensure_ascii=False))
        return False
    if cmd == "profile":
        if args.abstract and args.domain != "biology":
            raise ValueError("Use --domain biology for a single biomedical abstract")
        audit["profile"] = dict(domain=args.domain, adaptive=args.adaptive, abstract=args.abstract)
        if getattr(args, "study_type", None):
            audit["study_type"] = args.study_type
        return True
    if cmd == "graph":
        from triage import graph
        issue_ids(log)
        result = graph(log)
        inventory = visual_evidence.inventory(audit)
        if audit.get("confidential"):
            result = dict(tensions=result["tensions"], claims=len(result["claims"]),
                          edges=len(result["edges"]), visual_evidence={k: len(v) for k, v in inventory.items()})
        else:
            result["visual_evidence"] = inventory
        print(json.dumps(result, ensure_ascii=False))
        return False
    if cmd == "challenge":
        from precision import challenges as counters
        item = dict(points(log)).get(args.point)
        if not item:
            raise ValueError("Unknown point")
        print(json.dumps([counters(part, lines) for part in premises(item)],ensure_ascii=False))
        return False
    if cmd == "screen":
        from screening import scan, reading_units
        if args.source_only:
            if audit.get("confidential"):
                raise ValueError("Use the protected manuscript locally for the source-only reading")
            print(json.dumps([dict(start=i, lines=block) for i,block in reading_units(lines)],ensure_ascii=False))
        else:
            print(json.dumps(scan(log, lines, reference=args.reference, abstract=args.abstract), ensure_ascii=False))
        return False
    if cmd in ("receipt", "ready"):
        counts = dict(confidential=bool(audit.get("confidential")), rigorous=bool(audit.get("rigorous")),
                              contracts=bool(audit.get("contracts")), maps=len(audit.get("dossiers",{})),
                              revisions=sum(map(len,audit.get("map_history",{}).values())),
                              pages=len(audit["pages"]), inspected=sum(v["status"] in ("clear","issue") for v in audit["visuals"].values()),
                              claims=len(log.claims), references=len(audit["checks"]),
                              host_answers=len(audit.get("host_review", {}).get("answers", {})),
                              textless_pages=len(audit.get("textless_pages", [])),
                              blockers=len(issues(log, root)))
        if log._session:
            import review_scope
            counts["blockers"] += int(not review_scope.verified(log, root) or "export" not in log._permit["actions"])
        elif audit.get("contracts"):
            import review_scope
            counts["proof_complete"] = review_scope.verified(log, root)
            counts["blockers"] += int(not counts["proof_complete"])
        if cmd == "ready" and log._session:
            from pilot_cli import progress
            state = progress(log, root)
            for key in ("investigation_complete","proof_complete","complete","recommendation_available","export_allowed"):
                counts[key] = state[key]
        if cmd == "ready":
            import readiness
            state = readiness.readiness(log, root)
            counts["report_status"] = state["status"]
            counts["blocker_ids"] = state["blocker_ids"]
            counts["mode_match"] = (args.confidential == counts["confidential"] and
                                    (not args.contracts or (counts["contracts"] and counts["rigorous"])))
        print(json.dumps(counts))
        if cmd == "ready" and (counts["blockers"] or not counts["mode_match"]):
            raise SystemExit(1)
        return False
    if cmd == "host_plan":
        if audit.get("confidential") and (not args.output or args.output.resolve().parent != root.resolve()):
            raise ValueError("Confidential plans require --output inside the session directory")
        packet = json.dumps(host_review.plan(log, root, args.budget), ensure_ascii=False)
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(packet)
        else:
            print(packet)
        return False
    if cmd == "host_review":
        if audit.get("confidential") and args.answers.resolve().parent != root.resolve():
            raise ValueError("Keep confidential host answers inside the session directory")
        host_review.apply(log, root, args.answers)
        return True
    if cmd == "verification_usage":
        from second_pass import usage_summary
        print(json.dumps(usage_summary(root, audit["source"])))
        return False
    if cmd == "verification_plan":
        from second_pass import run_checks
        print(json.dumps(run_checks(log, root, adaptive=args.adaptive)))
        return False
    if cmd == "audit":
        if log.conference in journals.JOURNALS:
            journals.describe(log.conference)
        for name, item in points(log):
            print(name, refs(item), issue_ids(log)[name], "" if audit.get("confidential") else item.text)
        print(f"{len(lines)} lines, {len(audit['pages'])} PDF pages")
        errors = issues(log, root)
        if log._session or audit.get("contracts"):
            import review_scope
            if not review_scope.verified(log, root):
                errors.append("Proofread the current revision before export")
            if log._session and "export" not in log._permit["actions"]:
                errors.append("Export permission required")
        print("\n".join(errors) or "Ready for export")
        return False
    if cmd == "locate":
        hits = research.locate(lines, args.query, args.limit)
        if not hits:
            print("No lexical match. Try synonyms and inspect the page images before inferring an absence.")
        for start, end, n in hits:
            print(f"read {start} {end}  |  L{n}: {lines[n-1][:280]}")
        return False
    if cmd == "read":
        if not 1 <= args.start <= args.end <= len(lines):
            raise ValueError(f"Use line numbers 1 through {len(lines)}")
        for n in range(args.start, args.end + 1):
            print(f"{n}: {lines[n-1]}")
        spans = []
        for start, end in sorted(audit["spans"] + [[args.start, args.end]]):
            if spans and start <= spans[-1][1] + 1:
                spans[-1][1] = max(spans[-1][1], end)
            else:
                spans.append([start, end])
        audit["spans"] = spans
    elif cmd == "panel_read":
        page, label = str(args.page), required(args.label)
        if page not in audit["pages"]:
            raise ValueError("Unknown page")
        if label not in audit["displays"].get(page, {}):
            raise ValueError("Unknown display label on this page")
        display = audit["displays"].get(page, {}).get(label, {})
        if display.get("status", "pending") != "pending":
            if not (args.recheck or "").strip():
                raise ValueError("Record the image readout before comparing the display or disclose prior exposure with --recheck")
            audit.setdefault("display_history", []).append(dict(page=page, label=label,
                       prior=display.copy(), reason=args.recheck))
            display["status"] = "pending"
        panel = required(args.panel)
        reads = audit.setdefault("panel_reads", {}).setdefault(page, {}).setdefault(label, {})
        if not research.panel_gaps([panel], reads):
            raise ValueError("Panel readout already recorded. Preserve the initial observation.")
        reads[panel] = {k:required(getattr(args,k)) for k in
                        ("axes","legend","denominator","unit","uncertainty","readout","run")}
        if args.recheck or any(h["page"] == page and h["label"] == label
                                for h in audit.get("display_history", [])):
            reads[panel]["prior_exposure"] = args.recheck or "Previously compared display"
        reads[panel]["image_sha256"] = digest(image(log,root,args.page).read_bytes())
        visual_evidence.invalidate(audit, page)
    elif cmd == "display":
        path = image(log, root, args.page)
        claim = panel = None
        flags = []
        if args.box or args.claim_line is not None or args.claim_quote is not None:
            if not args.box or not args.claim_line or not args.claim_quote:
                raise ValueError("Use --box, --claim-line and --claim-quote together")
            claim = quoted_span(lines, args.claim_line, args.claim_quote)
            layout = None
            if "pdf_path" in audit:
                from scientific import crop_layout
                layout = crop_layout(pdf_bytes(audit), args.page)
            panel = research.crop(path, args.box, flags, layout=layout)
        row = research.record_display(audit, args, claim, panel, flags)
        if row.get("crop_flags") and not row.get("crop_review"):
            print("Inspect crop", *row["crop_flags"], "or explain with --crop-review")
        if panel:
            preview = root / "pages" / f"panel-{digest(panel)}.png"
            if preview.is_symlink() or (preview.exists() and
                    (not preview.is_file() or preview.stat().st_nlink != 1 or preview.read_bytes() != panel)):
                raise ValueError("Use an unmodified regular panel crop")
            if not preview.exists():
                with preview.open("xb") as stream:
                    stream.write(panel)
            print(preview)
    elif cmd == "visual":
        print(image(log, root, args.page))
        for label, row in audit.get("displays", {}).get(str(args.page), {}).items():
            print(label, row["status"], "" if audit.get("confidential") else row.get("finding", ""))
            if not audit.get("confidential"):
                missing = visual_evidence.gaps(audit, str(args.page), label, row)
                if missing:
                    print("Missing panels", *missing)
                if row.get("crop_flags") and not row.get("crop_review"):
                    print("Inspect crop", *row["crop_flags"])
        if not args.status:
            return False
        finding = required(args.finding)
        key = str(args.page)
        if any(v["finding"] == finding for k, v in audit["visuals"].items() if k != key):
            raise ValueError("Provide a distinct finding for the page")
        audit["visuals"][key] = dict(status=args.status, finding=finding)
        audit["checks"] = {k: v for k, v in audit["checks"].items()
                           if v["evidence"].get("page") != args.page}
    elif cmd == "verify":
        check(log, root, args, lines)
    elif cmd == "remove":
        withdraw(log, args.point)
    elif cmd == "dossier":
        if not log.get_claim(args.claim):
            raise ValueError("Unknown claim")
        data = dossier.read(root, args.record, lines, audit)
        if audit.get("contracts"):
            prior = audit.get("dossiers",{}).get(args.claim)
            contracts.validate(root,data,lines,prior)
            if prior and prior != data:
                audit.setdefault("map_history",{}).setdefault(args.claim,[]).append(prior)
        audit.setdefault("dossiers", {})[args.claim] = data
        print("Evidence map saved")
    elif cmd == "science":
        import science
        if not log.get_claim(args.claim):
            raise ValueError("Unknown claim")
        name, row = science.record(args.record, lines, quoted_span, private_root=root if audit.get("confidential") else None)
        audit.setdefault("science", {}).setdefault(args.claim, {})[name] = row
        print(row["status"] if audit.get("confidential") else f"{args.claim}/{name} {row['status']} · {row['finding']}")
    elif cmd in ("math", "literature"):
        if not log.get_claim(args.claim):
            raise ValueError("Unknown claim")
        if cmd == "literature":
            if audit.get("confidential") and args.source_file:
                session_policy.check_file(root, args.source_file)
            research.record_work(audit, args)
        else:
            from decimal import Decimal, DecimalException
            finding = required(args.finding)
            calculation = {}
            if args.operation or args.values:
                if not args.operation or not args.values:
                    raise ValueError("Supply both --operation and --values")
                try:
                    a, b = map(Decimal, args.values)
                    if not a.is_finite() or not b.is_finite():
                        raise ValueError("Expected finite numbers")
                    result = a - b if args.operation == "difference" else (
                        a / b if args.operation == "ratio" else (a - b) * 100 / b)
                except DecimalException as exc:
                    raise ValueError("Invalid numeric comparison") from exc
                calculation = dict(operation=args.operation, values=[str(a), str(b)], result=str(result))
                finding += f" [{args.operation}({a}, {b}) = {result}]"
            audit["math"][args.claim] = dict(finding=finding, **calculation)
            print(calculation.get("result", "Recorded") if audit.get("confidential") else finding)
    elif cmd == "journal_check":
        if log.conference not in journals.JOURNALS:
            raise ValueError("Select a journal first")
        binding = journal_binding(log, args.points)
        items = dict(points(log))
        for name in args.points:
            for ref in refs(items[name]):
                key = f"{name}/{ref}"
                check_row = audit["checks"].get(key, {})
                expected = check_binding(log, items[name], records(log)[ref])
                if check_row.get("verdict") != "supported" or check_row.get("binding") != expected:
                    raise ValueError(f"Verify {key} before assessing the journal criterion")
        audit.setdefault("journal", {})[args.criterion] = dict(
            finding=required(args.finding), points=args.points, binding=binding)
    elif cmd == "decision":
        decision = dict(confidence=args.confidence, abstain=args.abstain, reason=required(args.reason))
        details = (args.weakness, args.acceptance, args.effort, args.alternative, args.optional)
        if any(v is not None for v in details):
            if not args.revision or args.recommendation not in ("major", "minor"):
                raise ValueError("Structured changes require a major or minor --revision")
            item = dict(points(log)).get(args.weakness)
            if not item or not args.weakness.startswith("W") or not refs(item):
                raise ValueError("Select a verified weakness with --weakness W1")
            for ref in refs(item):
                check_row = audit["checks"].get(f"{args.weakness}/{ref}", {})
                if (check_row.get("verdict") != "supported" or
                        check_row.get("binding") != check_binding(log, item, records(log)[ref])):
                    raise ValueError("Select a verified weakness with --weakness W1")
            if not args.effort or not (args.acceptance or "").strip():
                raise ValueError("Supply --effort and a testable --acceptance condition")
            if args.effort == "experiment" and not (args.alternative or "").strip():
                raise ValueError("Explain with --alternative why a smaller change is insufficient")
            decision.update(weakness=args.weakness, acceptance=args.acceptance, effort=args.effort,
                            alternative=args.alternative, optional=args.optional)
        if log.conference in journals.JOURNALS:
            decision.update(recommendation=args.recommendation, revision=args.revision)
            problems = journals.decision_errors(log.conference, decision)
            if problems:
                raise ValueError(problems[0])
        elif args.recommendation or args.revision:
            raise ValueError("Journal recommendations require a journal session")
        elif args.abstain:
            log.review_outline.overall_score = None
        elif log.review_outline.overall_score is None:
            raise ValueError("Set overall_score first or use --abstain")
        if log._session and not args.abstain:
            import review_scope
            review_scope.check_impacts(log, decision, root, args.impacts)
        audit["decision"] = dict(decision, binding=decision_key(log))
    else:
        raise ValueError("Unknown audit command")
    return True
