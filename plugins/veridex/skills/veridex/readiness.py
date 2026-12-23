"""Shared three-state readiness / blocker registry for all export paths."""
from __future__ import annotations
from hashlib import sha256

def _code(message):
    text = str(message).casefold()
    blocked_cues = (
        "contradict", "conflict", "mismatch", "unsupported", "stale",
        "changed or missing", "invalid", "unresolved", "arithmetic mismatch",
        "export permission required", "resolves the expert dispute",
    )
    if any(cue in text for cue in blocked_cues):
        return "blocked"
    return "incomplete"


def blockers(log, root):
    """Return stable blocker objects derived from the current audit issues."""
    import audit
    import review_scope
    try:
        issues = list(audit.issues(log, root))
    except (ValueError, OSError) as exc:
        issues = [str(exc) or "Audit could not read the current source"]
    if (log._session or log.audit.get("contracts")) and not review_scope.verified(log, root):
        issues.append("Proofread the current revision before export")
    if log._session and "export" not in log._permit.get("actions", []):
        issues.append("Export permission required")
    result, seen = [], set()
    for message in issues:
        digest = sha256(str(message).encode()).hexdigest()[:8]
        identifier = "BLK-" + digest
        if identifier in seen:
            continue
        seen.add(identifier)
        result.append(dict(id=identifier, code=_code(message), reason=str(message)))
    return result


def readiness(log, root, advisories=None):
    """Return ready/blocked/incomplete status with named blocker IDs.

    Advisory-only output is PASS_WITH_ADVISORIES; any open blocker is BLOCKED.
    """
    items = blockers(log, root)
    notes = list(advisories if advisories is not None else log.audit.get("advisories", []))
    if items:
        status = "BLOCKED"
    elif notes:
        status = "PASS_WITH_ADVISORIES"
    else:
        status = "PASS"
    return dict(status=status, blockers=items,
                blocker_ids=[item["id"] for item in items], advisories=notes)


report_status = readiness


def summary(log, root, advisories=None):
    state = readiness(log, root, advisories)
    return dict(report_status=state["status"], blocker_ids=state["blocker_ids"],
                blockers=len(state["blockers"]), advisories=len(state["advisories"]))
