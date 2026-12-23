"""Bind claims about missing evidence to a versioned inventory of available sources."""

import json
import re
from pathlib import Path
from hashlib import sha256
from session_policy import UNTRUSTED_GUARD, check_file


def checked(root, record):
    if (
        not isinstance(record, dict)
        or set(record) - {"sources", "absence", "exclusions"}
        or not {"sources", "absence"} <= record.keys()
    ):
        raise ValueError("Expected sources and absence maps")
    sources, absence = record["sources"], record["absence"]
    if not isinstance(sources, dict) or not isinstance(absence, dict):
        raise ValueError("Invalid inventory")
    result = {}
    for key, name in sources.items():
        if key == "paper" or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key):
            raise ValueError("Use opaque source IDs")
        if name is None:
            result[key] = None
            continue
        if (
            not isinstance(name, str)
            or Path(name).name != name
            or Path(name).suffix not in (".md", ".txt", ".pdf", ".csv")
        ):
            raise ValueError("Use a local supplement filename")
        check_file(root, root / name)
        result[key] = dict(
            file=name, digest=sha256((root / name).read_bytes()).hexdigest()
        )
    provider_states = {"completed", "partial", "no_hit", "provider_failure", "not_started", "unavailable"}
    failed_states = {"provider_failure", "not_started", "unavailable"}
    optional_absence = {"provider_status", "result_count", "searched_at", "receipt_id",
                        "search_scope", "provider", "no_hit"}
    normalized_absence = {}
    for point, row in absence.items():
        if not isinstance(row, dict) or not re.fullmatch(r"(W|RQ|S)[0-9]+", point):
            raise ValueError("Bind absence to a review point")
        if set(row) - {"locations", "terms", "expected", "sources"} - optional_absence:
            raise ValueError("Unknown absence receipt field")
        for key in ("locations", "terms", "expected", "sources"):
            values = row.get(key)
            if (
                not isinstance(values, list)
                or not values
                or not all(isinstance(v, str) and v.strip() for v in values)
            ):
                raise ValueError(
                    "List inspected locations, terms, expected evidence and sources"
                )
        if not set(row["sources"]) <= set(sources) | {"paper"}:
            raise ValueError("Unknown evidence source")
        row = dict(row)
        if "provider_status" in row:
            status = row["provider_status"]
            if status not in provider_states:
                raise ValueError("Unknown absence provider status")
            if "result_count" in row:
                count = row["result_count"]
                if status in failed_states:
                    if count is not None:
                        raise ValueError("Unavailable absence providers cannot report zero hits; use null")
                elif type(count) is not int or count < 0:
                    raise ValueError("Use a nonnegative integer or null for absence result_count")
            elif status in failed_states:
                row["result_count"] = None
            for key in ("searched_at", "receipt_id", "search_scope", "provider"):
                if key in row and (not isinstance(row[key], str) or not row[key].strip()):
                    raise ValueError(f"Use nonempty {key} for the absence receipt")
            if "searched_at" in row:
                from datetime import date, datetime
                try:
                    datetime.fromisoformat(row["searched_at"].replace("Z", "+00:00"))
                except ValueError:
                    try:
                        date.fromisoformat(row["searched_at"])
                    except ValueError:
                        raise ValueError("Use an ISO date/time for searched_at") from None
            if "no_hit" in row and not isinstance(row["no_hit"], bool):
                raise ValueError("no_hit must be boolean")
        normalized_absence[point] = row
    absence = normalized_absence
    exclusions = record.get("exclusions", {})
    if not isinstance(exclusions, dict):
        raise ValueError("Expected point exclusions")
    for point, items in exclusions.items():
        if not isinstance(items, dict):
            raise ValueError("Expected source exclusions")
        for name, item in items.items():
            if (
                not result.get(name)
                or not isinstance(item, dict)
                or item.get("digest") != result[name]["digest"]
                or not isinstance(item.get("reason"), str)
                or not item["reason"].strip()
                or name in absence.get(point, {}).get("sources", [])
            ):
                raise ValueError("Explain each current, nonessential source exclusion")
    return dict(sources=result, absence=absence, exclusions=exclusions)


def dependencies(inv, point):
    excluded = inv.get("exclusions", {}).get(point, {})
    required = set(inv.get("absence", {}).get(point, {}).get("sources", []))
    if required.intersection(excluded) or required - {"paper"} - inv.get("sources", {}).keys():
        raise ValueError("Required absence source missing or excluded. Refresh inventory.")
    return {
        name: row
        for name, row in inv.get("sources", {}).items()
        if name not in excluded
    }


def replace(log, root, path):
    import audit

    check_file(root, path)
    from astra_review import unique

    data = checked(root, json.loads(path.read_text(), object_pairs_hook=unique))
    previous = log.audit.get("inventory", {})
    if previous == data:
        raise ValueError("Inventory unchanged")
    if not (set(data["absence"]) | set(data["exclusions"])) <= set(
        dict(audit.points(log))
    ):
        raise ValueError("Unknown review point")
    affected = {
        key
        for key in set(previous.get("absence", {})) | set(data["absence"])
        if previous.get("absence", {}).get(key) != data["absence"].get(key)
    }
    for key, point in audit.points(log):
        if dependencies(previous, key) != dependencies(data, key):
            affected.add(key)
    log.audit["inventory_rechecks"] = sorted(affected)
    log.audit["reopened"] = sorted(affected)
    for key in list(log.audit["checks"]):
        if key.split("/")[0] in affected:
            del log.audit["checks"][key]
    log.audit["inventory"] = data
    log.audit.pop("journal", None)
    log.audit.pop("proofread", None)


def tasks(log, root):
    inv = log.audit.get("inventory", {})
    for name, row in inv.get("sources", {}).items():
        if row:
            path = root / row["file"]
            check_file(root, path)
            if sha256(path.read_bytes()).hexdigest() != row["digest"]:
                raise ValueError(
                    "Supplement changed. Update inventory before continuing."
                )
    return inv


def statements(log):
    """Enumerate the report assertions after scoring, including the rationale."""
    import audit

    values = {
        "summary": log.review_outline.summary,
        "decision": log.audit["decision"]["reason"],
    }
    values.update({key: item.text for key, item in audit.points(log)})
    values.update(
        {"journal/" + k: v["finding"] for k, v in log.audit.get("journal", {}).items()}
    )
    state = log.audit
    decision = state["decision"]
    for key in ("revision", "alternative", "acceptance", "optional", "recommendation"):
        if decision.get(key):
            values[key] = decision[key]
    if log.review_outline.overall_score is not None:
        values["score"] = str(log.review_outline.overall_score)
    if state.get("no_weakness"):
        values["scope"] = state["no_weakness"]
    for page, row in state["visuals"].items():
        if row.get("status") == "issue":
            values["page/" + page] = row["finding"]
    for page, displays in state["displays"].items():
        for label, row in displays.items():
            if row.get("finding"):
                values[f"display/{page}/{label}"] = row["finding"]
    for ref, rows in state["literature"].items():
        for i, row in enumerate(rows):
            if not row.get("superseded"):
                values[f"literature/{ref}/{i}"] = row["comparison"]
    for ref, rows in state.get("science", {}).items():
        for name, row in rows.items():
            values[f"science/{ref}/{name}"] = row["finding"]
    for ref, row in state["math"].items():
        values[f"math/{ref}"] = row["finding"]
    for ref, row in state["checks"].items():
        for field in ("challenge", "rationale"):
            if row.get(field):
                values[f"evidence/{ref}/{field}"] = row[field]
    for task, row in state.get("host_review", {}).get("answers", {}).items():
        if row.get("status"):
            values[f"host/{task}/status"] = str(row["status"])
        if row.get("finding"):
            values[f"host/{task}/finding"] = str(row["finding"])
        for name, item in row.get("supplements", {}).items():
            if item.get("outcome"):
                values[f"supplement/{name}/{task}/outcome"] = str(item["outcome"])
            for field in ("reason", "resolution"):
                if item.get(field):
                    values[f"supplement/{name}/{task}/{field}"] = str(item[field])
        for uid, resolution in row.get("resolutions", {}).items():
            if resolution.get("outcome"):
                values[f"resolution/{task}/{uid}/outcome"] = str(resolution["outcome"])
            for field in ("reason", "impact", "quote"):
                if resolution.get(field):
                    values[f"resolution/{task}/{uid}/{field}"] = str(resolution[field])
        resolution = row.get("resolution")
        if isinstance(resolution, dict):
            for field in ("outcome", "point", "alternative", "reason", "quote",
                          "observation", "region"):
                if resolution.get(field):
                    values[f"discovery/{task}/{field}"] = str(resolution[field])
        comparison = row.get("comparison")
        if isinstance(comparison, dict):
            for field in ("advance", "coverage", "limitations"):
                if comparison.get(field):
                    values[f"priority/{task}/{field}"] = str(comparison[field])
            if comparison.get("closest") is not None:
                values[f"priority/{task}/closest"] = str(comparison["closest"])
            if comparison.get("limited") is True:
                values[f"priority/{task}/limited"] = "limited"
        rebuttal = row.get("rebuttal")
        if isinstance(rebuttal, dict):
            for field in ("outcome", "alternative", "resolution", "quote", "line"):
                if rebuttal.get(field):
                    values[f"rebuttal/{task}/{field}"] = str(rebuttal[field])
        spans = row.get("spans")
        if isinstance(spans, list):
            for i, span in enumerate(spans):
                if isinstance(span, dict):
                    for field in ("line", "quote", "reason", "claim", "disposition"):
                        if span.get(field):
                            values[f"extract/{task}/{i}/{field}"] = str(span[field])
        sources = row.get("sources")
        if isinstance(sources, list) and sources:
            values[f"quantity/{task}"] = ", ".join(str(s) for s in sources)
    for i, entry in enumerate(state.get("dissent", [])):
        if entry.get("task"):
            values[f"dissent/{i}/task"] = str(entry["task"])
        for label, row in (("prior", entry.get("prior") or {}),
                           ("current", entry.get("current") or {})):
            if row.get("status"):
                values[f"dissent/{i}/{label}/status"] = str(row["status"])
            if row.get("finding"):
                values[f"dissent/{i}/{label}/finding"] = str(row["finding"])
    return {
        f"{key}/{i}": sentence
        for key, value in values.items()
        for i, sentence in enumerate(re.split(r"(?<=[.!?])\s+|\n+", value or ""), 1)
        if sentence.strip()
    }


def draft(log, root, formatter, evidence, origins=None):
    import audit

    options = {} if origins is None else {"origins": origins}
    text = formatter(log, include_evidence=evidence, **options)
    text += audit.report(log, root, evidence)
    host = log.audit.get("host_review", {}).get("answers", {})
    resolutions = host.get("synthesis", {}).get("resolutions", {})
    for uid, opinion in sorted(log.audit.get("specialists", {}).items()):
        if opinion.get("superseded") or opinion.get("generation") != log.audit.get("generation", 0):
            continue
        answer = opinion["answer"]
        outcome = resolutions.get(uid, {}).get("outcome", "unresolved")
        text += f"\nSpecialist {opinion['question']} · {answer['status']} · {outcome}\n"
        if evidence:
            text += answer["finding"] + "\n"
            resolution = resolutions.get(uid)
            if resolution:
                text += f"{resolution['reason']} · {resolution['impact']}\n"
    for entry in log.audit.get("dissent", []):
        task = entry.get("task", "")
        prior = entry.get("prior") or {}
        current = entry.get("current") or {}
        text += (
            f"\nHost dissent {task} · {prior.get('status', 'unknown')} → "
            f"{current.get('status', 'unknown')}\n"
        )
        if evidence:
            for label, row in (("Prior", prior), ("Current", current)):
                if row.get("finding"):
                    text += f"{label}: {row['finding']}\n"
    for task, row in sorted(host.items()):
        for name, item in sorted(row.get("supplements", {}).items()):
            text += f"\nSupplement {name} · {task} · {item.get('outcome', '')}\n"
            if evidence:
                text += str(item.get("reason", "")) + "\n"
                if item.get("resolution"):
                    text += str(item["resolution"]) + "\n"
        status = row.get("status")
        if task == "synthesis":
            text += f"\nHost synthesis · {status}\n"
        else:
            text += f"\nHost {task} · {status}\n"
        if not evidence:
            continue
        if row.get("finding"):
            text += str(row["finding"]) + "\n"
        for uid, resolution in sorted(row.get("resolutions", {}).items()):
            text += (
                f"\nSpecialist resolution {uid} · "
                f"{resolution.get('outcome', 'unresolved')}\n"
            )
            for field in ("reason", "impact", "quote"):
                if resolution.get(field):
                    text += str(resolution[field]) + "\n"
        resolution = row.get("resolution")
        if isinstance(resolution, dict):
            text += f"\nDiscovery resolution {task} · {resolution.get('outcome', '')}\n"
            for field in ("alternative", "reason", "quote", "observation", "region"):
                if resolution.get(field):
                    text += str(resolution[field]) + "\n"
        comparison = row.get("comparison")
        if isinstance(comparison, dict):
            text += f"\nPriority comparison {task}\n"
            for field in ("advance", "coverage", "limitations"):
                if comparison.get(field):
                    text += str(comparison[field]) + "\n"
            if comparison.get("closest") is not None:
                text += f"Closest prior edition: {comparison['closest']}\n"
            elif comparison.get("limited") is True:
                text += "No eligible prior edition; limited comparison\n"
        rebuttal = row.get("rebuttal")
        if isinstance(rebuttal, dict):
            text += f"\nRebuttal {task} · {rebuttal.get('outcome', '')}\n"
            for field in ("alternative", "resolution", "quote"):
                if rebuttal.get(field):
                    text += str(rebuttal[field]) + "\n"
        spans = row.get("spans")
        if isinstance(spans, list) and spans:
            text += f"\nExtract {task} · {len(spans)} spans\n"
            for span in spans:
                if not isinstance(span, dict):
                    continue
                line = f"L{span.get('line', '?')}: {span.get('quote', '')}"
                for field in ("disposition", "claim", "reason"):
                    if span.get(field):
                        line += f" · {span[field]}"
                text += line + "\n"
        sources = row.get("sources")
        if isinstance(sources, list) and sources:
            text += f"\nQuantity {task} · sources: {', '.join(str(s) for s in sources)}\n"
    if not log._session:
        return text
    policy = log._permit
    text += (
        f"\nTarget venue · {policy['venue']} · {policy['track']} · {policy['cycle']}\n"
    )
    mode = "fresh-context" if "blind-review" in policy["capabilities"] else "self-check"
    return text + f"Statement verification · {mode} (host declaration)\n"


def check_report(log, root, args, formatter, save_legacy=None):
    import audit
    from session_store import commit

    problems = audit.issues(log, root)
    if problems:
        raise ValueError(problems[0])
    plan = dict(
        session=log._session[0] if log._session else "contract",
        revision=log._session[1] if log._session else audit.decision_key(log),
        decision=audit.fingerprint(log.audit["decision"]),
        statements=statements(log),
        references=sorted(log.audit["checks"]),
        mode="fresh-context"
        if log._session and "blind-review" in log._permit["capabilities"]
        else "self-check",
        anchors={k: v["evidence"] for k, v in log.audit["checks"].items()},
    )
    evidence = not (log.audit.get("confidential") or args.no_evidence)
    origins = []
    body = draft(log, root, formatter, evidence, origins)
    from research_checks import rendered_citation_issues
    citation_problems = list(rendered_citation_issues(log.audit, body))
    if citation_problems:
        raise ValueError(citation_problems[0])
    plan.update(
        draft=body, include_evidence=evidence, publication_revision=log._session[1] + 1 if log._session else None
    )
    plan["sources"] = dict(
        paper=log.audit["source"],
        supplements=log.audit.get("inventory", {}).get("sources", {}),
    )
    plan["rendered"] = {}
    offset = 0
    occurrences = {}
    for clause in re.split(r"(?<=[.!?])\s+|\n+", body):
        if not clause.strip():
            continue
        start = body.index(clause, offset)
        offset = start + len(clause)
        origin = next((key for lo, hi, key in origins if lo <= start < hi), "report")
        if origin in ("report", "template") and clause in {
            "# Veridex · Scientific peer review",
            "## Summary",
            "## Strengths",
            "## Weaknesses",
            "## Questions for Authors",
            "## Overall Score",
            "## Evidence",
            "## Review checks",
            "## Journal assessment",
        }:
            continue
        base = f"draft/{origin}/{audit.fingerprint(clause)}"
        occurrences[base] = occurrences.get(base, 0) + 1
        key = f"{base}/{occurrences[base]}"
        plan["statements"][key] = clause
        plan["rendered"][key] = dict(start=start, end=offset, origin=origin)
    plan["dependencies"] = clause_map(log, plan)
    plan["summary_review"] = (
        UNTRUSTED_GUARD + " For each summary sentence give its inference and the exact anchor "
        "for each required check in support."
    )
    plan["untrusted_data_guard"] = UNTRUSTED_GUARD
    if args.output:
        check_file(root, args.output, new=True)
        with args.output.open("x") as f:
            json.dump(plan, f)
        return {"statements": len(plan["statements"])}
    check_file(root, args.reply)
    from astra_review import unique

    record = json.loads(args.reply.read_text(), object_pairs_hook=unique)
    if not isinstance(record, dict) or record.get("plan") != plan:
        raise ValueError("Stale final review")
    reader = record.get("reader")
    if plan["mode"] == "fresh-context":
        if (
            not isinstance(reader, dict)
            or reader.get("fresh") is not True
            or reader.get("host") != log._permit["host"]
            or reader.get("model") != log._permit["model"]
            or not isinstance(reader.get("id"), str)
            or not reader["id"].strip()
            or reader["id"].strip().casefold()
            == log.audit.get("discovery", {}).get("reader", "").casefold()
        ):
            raise ValueError("Require a fresh reader declaration on the approved host")
    checks = record.get("checks")
    if not isinstance(checks, dict) or checks.keys() != plan["statements"].keys():
        raise ValueError("Check every report sentence")
    for key, item in checks.items():
        if not isinstance(item, dict) or item.get("supported") is not True:
            raise ValueError("Revise the unsupported report statement")
        refs = item.get("references")
        point = key.split("/")[0]
        if (
            point == "evidence"
            and isinstance(refs, list)
            and "/".join(key.split("/")[1:3]) not in refs
        ):
            raise ValueError("Cite the underlying evidence check")
        if re.fullmatch(r"(W|RQ)\d+", point) or plan["mode"] == "fresh-context":
            if (
                not isinstance(item.get("countercheck"), str)
                or not item["countercheck"].strip()
            ):
                raise ValueError(
                    "Document the strongest counterevidence or alternative"
                )
        if (
            point in ("acceptance", "revision", "alternative")
            and log.audit["decision"].get("weakness")
            and isinstance(refs, list)
        ):
            if not any(
                isinstance(r, str)
                and r.startswith(log.audit["decision"]["weakness"] + "/")
                for r in refs
            ):
                raise ValueError("Bind the revision to the verified weakness")
        if (
            not isinstance(refs, list)
            or not refs
            or not all(r in plan["references"] for r in refs)
            or (
                re.fullmatch(r"(S|W|RQ)\d+", point)
                and not any(r.startswith(point + "/") for r in refs)
            )
            or not isinstance(item.get("reason"), str)
            or not item["reason"].strip()
        ):
            raise ValueError("Supply verified point references and an explanation")
    for key, dependency in plan["dependencies"].items():
        item = checks[key]
        refs = dependency["references"]
        if set(item["references"]) != set(refs):
            raise ValueError("Use exactly the clause-specific evidence references")
        if key.startswith("summary/"):
            support = item.get("support")
            if (
                not isinstance(support, dict)
                or set(support) != set(refs)
                or not all(
                    isinstance(support[r], dict)
                    and support[r].get("anchor") == plan["anchors"][r]
                    and isinstance(support[r].get("inference"), str)
                    and support[r]["inference"].strip()
                    for r in refs
                )
            ):
                raise ValueError("Explain summary support against each original anchor")
    log.audit["proofread"] = dict(
        dependencies=plan["dependencies"],
        rendered=plan["rendered"],
        sources=plan["sources"],
        binding=plan["decision"],
        checks=checks,
        reader=reader,
        mode=plan["mode"],
        sentences=audit.fingerprint(statements(log)),
        draft_digest=sha256(body.encode()).hexdigest(),
        evidence=evidence,
        publication_revision=plan["publication_revision"],
    )
    if log._session:
        commit(root, log)
    else:
        save_legacy(log, str(root))
    return {"checked": len(checks)}


def verified(log, root=None):
    import audit

    proof = log.audit.get("proofread", {})
    valid = bool(
        log.audit.get("decision")
        and proof.get("dependencies")
        and proof.get("draft_digest")
        and (not log._session or (isinstance(proof.get("publication_revision"), int)
             and log._session[1] == proof["publication_revision"]))
        and proof.get("binding") == audit.fingerprint(log.audit["decision"])
        and proof.get("sentences") == audit.fingerprint(statements(log))
    )
    if not valid or root is None:
        return valid
    from review_cli import format_review
    if type(proof.get("evidence")) is not bool:
        return False
    try:
        body = draft(log, root, format_review, proof["evidence"])
    except ValueError:
        return False
    return sha256(body.encode()).hexdigest() == proof["draft_digest"]


def clause_map(log, plan):
    """Bind each structured assertion and its rendered copies to current checks."""
    import audit

    refs = plan["references"]
    points = {
        name: [ref for ref in refs if ref.startswith(name + "/")]
        for name, _ in audit.points(log)
    }
    state = log.audit
    origins = {}
    result = {}
    for key, text in plan["statements"].items():
        parts = key.split("/")
        kind = parts[0]
        required = set(points.get(kind, []))
        if kind == "evidence":
            required.add("/".join(parts[1:3]))
        elif kind == "journal":
            for point in state["journal"][parts[1]]["points"]:
                required.update(points.get(point, []))
        elif kind in ("science", "literature", "math"):
            required.update(r for r in refs if r.split("/")[-1] == parts[1])
        elif kind in ("revision", "acceptance", "alternative"):
            required.update(points.get(state["decision"].get("weakness"), []))
        elif kind == "summary":
            for claim in state.get("summary_claims", []):
                matches = [r for r in refs if r.endswith("/" + claim)]
                if not matches:
                    raise ValueError("Summary claim lacks a verified point")
                required.update(matches)
        elif kind == "draft":
            owner = plan.get("rendered", {}).get(key, {}).get("origin", "report")
            if owner.startswith("record/"):
                required.update(
                    r for r in refs if r.endswith("/" + owner.split("/")[1])
                )
            elif owner != "report":
                for origin in origins:
                    if origin.startswith(owner + "/"):
                        required.update(result[origin]["references"])
            else:
                for origin, sentence in origins.items():
                    if sentence.strip() in text:
                        required.update(result[origin]["references"])
                required.update(r for r in refs if r in text)
        if kind != "draft":
            origins[key] = text
        # Without narrower provenance require the complete evidence set.
        result[key] = dict(
            references=sorted(required or refs),
            digest=audit.fingerprint(
                [text, sorted(required or refs), plan["decision"]]
            ),
        )
    return result


def check_impacts(log, decision, root, path):
    """A score needs an explicit, current reconciliation of material uncertainty."""
    from astra_review import unique

    if not path:
        raise ValueError("A scored pilot decision requires --impacts or --abstain")
    check_file(root, path)
    record = json.loads(path.read_text(), object_pairs_hook=unique)
    checks = log.audit["checks"]
    if (
        not isinstance(record, dict)
        or type(record.get("revision")) is not int
        or record.get("revision") != log._session[1]
        or record.get("rationale") != decision["reason"]
        or record.get("stable") is not True
        or not checks
        or not isinstance(record.get("assessments"), dict)
        or record["assessments"].keys() != checks.keys()
    ):
        raise ValueError(
            "Reconcile the current rationale and every evidence check or abstain"
        )
    for item in record["assessments"].values():
        if (
            not isinstance(item, dict)
            or item.get("could_reverse") is not False
            or not all(
                isinstance(item.get(k), str) and item[k].strip()
                for k in ("alternative", "resolution")
            )
        ):
            raise ValueError("Decision-changing limitations require abstention")
    decision["impacts"] = record


def assess_sources(root, task, row):
    sources = task["source_versions"]
    responses = row.get("supplements")
    if not isinstance(responses, dict) or responses.keys() != sources.keys():
        raise ValueError("Assess every supplement for this point")
    for name, src in sources.items():
        item = responses[name]
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("reason"), str)
            or not item["reason"].strip()
            or item.get("digest") != (src or {}).get("digest")
        ):
            raise ValueError("Supply current supplement digest and reassessment")
        outcome = item.get("outcome")
        if outcome == "excluded":
            if name in task.get("absence_scope", {}).get("sources", []):
                raise ValueError("Required absence source cannot be excluded")
            continue
        if not src or outcome not in ("supports", "changes", "contradicts"):
            raise ValueError("Required supplement unavailable or unassessed")
        path = root / src["file"]
        check_file(root, path)
        data = path.read_bytes()
        if sha256(data).hexdigest() != src["digest"]:
            raise ValueError("Supplement changed")
        if outcome == "contradicts" and row["status"] == "supported":
            raise ValueError("Reconcile the contradictory supplement before support")
        if path.suffix == ".pdf":
            from pdf_guard import parse
            pdf = parse(data)
            page = item.get("page")
            if type(page) is not int or not 1 <= page <= len(pdf):
                raise ValueError("Identify a supplement page")
            if "region" in item:
                if not all(
                    isinstance(item.get(k), str) and item[k].strip()
                    for k in ("region", "observation")
                ):
                    raise ValueError("Identify a visible region and observation")
                continue
            lines = pdf[page - 1].splitlines()
        else:
            lines = data.decode("utf-8").splitlines()
        line, quote = item.get("line"), item.get("quote")
        if (
            type(line) is not int
            or not 1 <= line <= len(lines)
            or not isinstance(quote, str)
            or not quote.strip()
            or quote not in lines[line - 1]
        ):
            raise ValueError("Cite an exact supplement line and quote")
    for item in responses.values():
        if item.get("outcome") == "changes" and row["status"] == "supported":
            resolution = item.get("resolution")
            if not isinstance(resolution, str) or not resolution.strip() or resolution.strip() == item["reason"].strip():
                raise ValueError("Explain how the changed supplement was reconciled with the supported point")
    return responses


def absence_issues(log):
    """Provider failures/unavailable searches never support an absence claim."""
    inv = log.audit.get("inventory", {})
    for point, row in inv.get("absence", {}).items():
        status = row.get("provider_status")
        if status in ("provider_failure", "not_started", "unavailable"):
            yield f"Absence evidence unavailable for {point} ({status}); resolve the search or withdraw the absence claim"
        if row.get("result_count") is None and status in ("provider_failure", "not_started", "unavailable"):
            continue
