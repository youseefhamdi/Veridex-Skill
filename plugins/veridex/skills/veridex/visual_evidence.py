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


# Medical-image / visible-PHI policy state. No DICOM parsing or OCR is used.
def pixel_privacy(state, page):
    """Return the recorded pixel-privacy state for a page, defaulting to unresolved."""
    page = str(page)
    row = state.get("pixel_privacy", {}).get(page)
    if not isinstance(row, dict):
        return dict(status="unresolved")
    return row


def mark_pixel_review(state, page, reviewer, note):
    """Record human visual review of burned-in/pixel identifiers."""
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Supply the reviewer identity")
    if not isinstance(note, str) or not note.strip():
        raise ValueError("Describe the visual privacy review")
    page = str(page)
    state.setdefault("pixel_privacy", {})[page] = dict(
        status="reviewed", reviewer=reviewer.strip(), note=note.strip()
    )
    return state["pixel_privacy"][page]


def privacy_issues(state):
    """Any flagged pixel-privacy page must be resolved by human visual review."""
    for page, row in state.get("pixel_privacy", {}).items():
        if not isinstance(row, dict) or row.get("status") != "reviewed" or not all(
            isinstance(row.get(k), str) and row[k].strip() for k in ("reviewer", "note")
        ):
            yield f"Resolve pixel privacy on page {page} by visual review; metadata cleanup does not remove burned-in identifiers"
