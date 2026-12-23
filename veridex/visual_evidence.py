"""Version page-local display observations independently of other displays."""
from hashlib import sha256
import json

from dependency_diff import changed_links
from panel_coverage import panel_gaps


def reads(state, page, label):
    return state.get("panel_reads", {}).get(page, {}).get(label, {})


def version(state, page, label):
    row = state.get("displays", {}).get(page, {}).get(label)
    if not row:
        return None
    data = [state.get("pdf"), state["pages"][page], page, label, row, reads(state, page, label)]
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def gaps(state, page, label, row):
    return panel_gaps(row.get("expected_panels", []), reads(state, page, label))


def bind(state, evidence, label, panel):
    if "page" not in evidence:
        raise ValueError("Supply --page and --region for a display")
    page = str(evidence["page"])
    row = state.get("displays", {}).get(page, {}).get(label, {})
    if row.get("status") not in ("match", "conflict"):
        raise ValueError("Resolve the named display first")
    if gaps(state, page, label, row) or (row.get("crop_flags") and not row.get("crop_review")):
        raise ValueError("Resolve missing panels and crop warnings first")
    if panel is not None:
        observations = reads(state, page, label)
        if panel not in observations:
            raise ValueError("Use an exact recorded panel ID")
        evidence["display_panel"] = panel
        evidence["display_run"] = observations[panel]["run"]
    evidence.update(display_label=label, display_version=version(state, page, label))


def stale(state):
    recorded, current = {}, {}
    for key, check in state["checks"].items():
        evidence = check["evidence"]
        label = evidence.get("display_label")
        if label:
            recorded[key] = {label: evidence.get("display_version") or "missing"}
            value = version(state, str(evidence["page"]), label)
            if value:
                current[key] = {label: value}
    return changed_links(recorded, current)


def invalidate(state, page):
    # Legacy page-only citations have no narrower dependency to compare.
    affected = set(stale(state))
    for key, check in list(state["checks"].items()):
        evidence = check["evidence"]
        if key in affected or (str(evidence.get("page")) == page and not evidence.get("display_label")):
            del state["checks"][key]
    state.pop("decision", None)
    state.pop("proofread", None)


def inventory(state):
    displays, links = [], []
    for page, rows in state.get("displays", {}).items():
        for label, row in rows.items():
            displays.append(dict(page=int(page), label=label, status=row["status"],
                version=version(state, page, label), crop_sha256=row.get("crop_sha256"),
                box=row.get("box"), flags=row.get("crop_flags", []),
                reviewed=bool(row.get("crop_review")), expected=row.get("expected_panels", []),
                observed=list(reads(state, page, label)), missing=gaps(state, page, label, row)))
    outdated = set(stale(state))
    for key, check in state["checks"].items():
        evidence = check["evidence"]
        if "display_label" in evidence:
            point, ref = key.split("/", 1)
            links.append(dict(point=point, issue=state.get("issue_ids", {}).get(point), ref=ref,
                page=evidence["page"], label=evidence["display_label"], panel=evidence.get("display_panel"),
                run=evidence.get("display_run"), version=evidence["display_version"],
                current=key not in outdated, verdict=check["verdict"]))
    return dict(displays=displays, links=links)
