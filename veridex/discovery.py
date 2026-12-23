"""Source-only reading and reconciliation. No client dispatch or external lookup."""

from venue_policy import digest
from screening import reading_units
from session_policy import guard
import re


def plan(log, root, budget):
    import audit
    import review_scope

    if not 0 <= budget <= 500:
        raise ValueError("Invalid batch budget")
    lines = audit.source(log, root)
    state = log.audit
    if state.get("pdf"):
        audit.pdf_bytes(state)
    sources = review_scope.tasks(log, root).get("sources", {})
    tasks = {}
    for start, block in reading_units(lines):
        tasks[f"read/{start}"] = dict(
            start=start,
            lines=block,
            instruction="Read without prior findings. Identify serious defects and strengths, including unsupported scope, negative outcomes, distant exceptions and unreported assumptions. Trace symbols and aliases into appendices. Recompute counts with denominators and units. Verify claim direction against actual ablations. Distinguish a less precise citation from a false one. Check the entire paper before flagging. Cite locally and explain empty blocks.",
        )
    for name, source in sources.items():
        if not source:
            continue
        data = (root / source["file"]).read_bytes()
        if source["file"].endswith(".pdf"):
            from pdf_guard import parse
            pdf = parse(data)
            for page in range(1, len(pdf) + 1):
                tasks[f"page/{name}/{page}"] = dict(
                    source=name,
                    digest=source["digest"],
                    page=page,
                    instruction="Inspect the original supplement page and reconcile it with main-paper claims and figures.",
                )
        else:
            for start, block in reading_units(data.decode("utf-8").splitlines()):
                tasks[f"supplement/{name}/{start}"] = dict(
                    source=name,
                    digest=source["digest"],
                    start=start,
                    lines=block,
                    instruction="Check definitions, exceptions, ablations and scope against the main paper.",
                )
    for page in state["pages"]:
        tasks[f"page/{page}"] = dict(
            page=int(page),
            instruction="Inspect the original page. Read figures before captions. Reconcile axes, units, legend, subgroup, uncertainty, caption and distant references. Separate visual style from errors that affect interpretation. Retain strengths as well as errors. Authors resolve visual issues.",
        )
    for task in tasks.values():
        task["instruction"] = guard(task.get("instruction", ""))
    binding = digest(
        [
            log._session[0],
            state.get("generation", 0),
            state["source"],
            state.get("pdf"),
            sources,
            tasks,
            budget,
        ]
    )
    return dict(plan=binding, tasks=tasks, missing=[], blocked=[], sources=sources)


def validate(task, unit, answer):
    items = answer.get("candidates")
    if not isinstance(items, list):
        raise ValueError("List discoveries or supply an empty candidates array")
    for candidate in items:
        if not isinstance(candidate, dict) or candidate.get("kind") not in (
            "concern",
            "strength",
        ):
            raise ValueError("Classify the candidate as concern or strength")
        for field in ("observation", "impact"):
            if (
                not isinstance(candidate.get(field), str)
                or not candidate[field].strip()
            ):
                raise ValueError("Explain the discovery and its impact")
        if task.startswith("page/"):
            if (
                not isinstance(candidate.get("region"), str)
                or not candidate["region"].strip()
            ):
                raise ValueError("Identify the page region")
        else:
            line = candidate.get("line")
            quote = candidate.get("quote")
            if (
                type(line) != int
                or not unit["start"] <= line < unit["start"] + len(unit["lines"])
                or not isinstance(quote, str)
                or not quote.strip()
                or quote not in unit["lines"][line - unit["start"]]
            ):
                raise ValueError("Supply exact discovery evidence in this reading unit")
    concern = any(c["kind"] == "concern" for c in items)
    expected = (
        ("issue" if concern else "clear") if task.startswith("page/") else "supported"
    )
    if answer["status"] != expected:
        raise ValueError("Complete the reading and record each concern as a candidate")


def active(log):
    record = log.audit.get("discovery", {})
    return record if record.get("generation") == log.audit.get("generation", 0) else {}


def extend(log, tasks):
    import audit

    record = active(log)
    if not record:
        return
    points = {k: v.text for k, v in audit.points(log)}
    for unit, answer in record["answers"].items():
        for i, item in enumerate(answer["candidates"], 1):
            tasks[f"resolve/{unit}/{i}"] = dict(
                input=dict(candidate=item, unit=unit, points=points),
                instruction=guard(
                    "Check the candidate against primary evidence. State the strongest contrary reading "
                    "and its resolution. Link a retained point or refute with evidence. A plausible "
                    "unresolved candidate blocks sign-off."
                ),
            )
    tasks["synthesis"]["input"]["discovery_attempt"] = record["attempt"]


def reconcile(log, root, task, row):
    import audit

    if row["status"] != "supported":
        return {}
    resolution = row.get("resolution")
    if not isinstance(resolution, dict) or resolution.get("outcome") not in (
        "retain",
        "dismiss",
    ):
        raise ValueError("Resolve the discovered candidate")
    for k in ("alternative", "reason"):
        if not isinstance(resolution.get(k), str) or not resolution[k].strip():
            raise ValueError("Explain the strongest alternative and resolution")
    if resolution["outcome"] == "retain":
        point = resolution.get("point")
        kind = task["input"]["candidate"]["kind"]
        if (
            not isinstance(point, str)
            or point not in task["input"]["points"]
            or not point.startswith("S" if kind == "strength" else ("W", "RQ"))
        ):
            raise ValueError("Link the candidate to a corresponding report point")
    if "source" in resolution:
        from review_scope import tasks, assess_sources

        name = resolution["source"]
        sources = tasks(log, root)["sources"]
        if not isinstance(name, str) or name not in sources or not sources[name]:
            raise ValueError("Unknown supplement")
        src = sources[name]
        if src["file"].endswith(".pdf"):
            from pdf_guard import parse
            pdf = parse((root / src["file"]).read_bytes())
            page = resolution.get("page")
            if (
                type(page) is not int
                or not 1 <= page <= len(pdf)
                or not all(
                    isinstance(resolution.get(k), str) and resolution[k].strip()
                    for k in ("region", "observation")
                )
            ):
                raise ValueError("Cite a supplement page, region and observation")
        else:
            assess_sources(
                root,
                {"source_versions": {name: src}},
                {
                    "supplements": {
                        name: dict(resolution, digest=src["digest"], outcome="supports")
                    }
                },
            )
        return {"resolution": resolution}
    if "page" in resolution:
        page = resolution["page"]
        if (
            type(page) != int
            or str(page) not in log.audit["pages"]
            or log.audit["visuals"].get(str(page), {}).get("status")
            not in ("clear", "issue")
            or not isinstance(resolution.get("region"), str)
            or not resolution["region"].strip()
            or not isinstance(resolution.get("observation"), str)
            or not resolution["observation"].strip()
        ):
            raise ValueError("Cite an inspected page, region and observation")
        audit.pdf_bytes(log.audit)
        return {"resolution": resolution}
    if type(resolution.get("line")) != int or not isinstance(
        resolution.get("quote"), str
    ):
        raise ValueError("Cite numbered evidence for the resolution")
    audit.quoted_span(audit.source(log, root), resolution["line"], resolution["quote"])
    return {"resolution": resolution}


def literature(log):
    """Separate edition eligibility from topical overlap and later developments."""
    from research_checks import eligible
    from datetime import date

    results = {}
    for claim in log.claims:
        if claim.type.casefold() not in (
            "novelty",
            "priority",
            "baseline",
            "citation",
        ) and not re.search(
            r"\b(first|novel|previously undocumented|state.of.the.art)\b",
            claim.text,
            re.I,
        ):
            continue
        buckets = dict(prior=[], later=[], unverified=[])
        for i, row in enumerate(log.audit.get("literature", {}).get(claim.id, []), 1):
            if row.get("superseded"):
                continue
            category = "unverified"
            if (
                row.get("published")
                and row.get("cutoff")
                and row.get("retrieved")
                and date.fromisoformat(row["retrieved"]) <= date.today()
            ):
                if eligible(row):
                    category = "prior"
                elif row["published"] > row["cutoff"] and eligible(
                    dict(row, cutoff=row["published"])
                ):
                    category = "later"
            buckets[category].append(
                dict(
                    index=i,
                    edition=row.get("arxiv") or row.get("doi"),
                    published=row.get("published"),
                    comparison=row.get("comparison"),
                )
            )
        for entries in buckets.values():
            entries.sort(key=lambda item: item["published"] or "", reverse=True)
        results[claim.id] = dict(
            buckets, cutoff=log.audit.get("cutoff"), claim=claim.text
        )
    return results
