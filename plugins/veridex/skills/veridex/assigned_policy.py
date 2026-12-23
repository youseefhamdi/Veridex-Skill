"""Release-controlled permissions, separate from operator declarations."""
from datetime import date
from typing import NamedTuple


class Rule(NamedTuple):
    source: str
    checked: date
    expires: date
    actions: frozenset[str]


# No venue has been independently cleared for this release's full cloud review.
# Use exact venue, track, cycle, paper type and provider. Never infer permission
# from a rubric, a user-supplied URL, a neighboring year or an unknown venue.
RULES: dict[tuple[str, str, str, str, str], Rule] = {}


def enforce(record, operation="review"):
    if record.get("role") != "assigned":
        return
    key = tuple(record.get(k) for k in ("venue", "track", "cycle", "paper_type", "provider"))
    rule = RULES.get(key)
    required = set(record.get("actions", ())) | {operation, "cloud", "critique", "recommendation"}
    if (rule is None or not rule.checked <= date.today() <= rule.expires
            or not rule.source.startswith("https://") or record.get("rules") != rule.source
            or not required <= rule.actions):
        raise ValueError("Assigned review blocked: no current independent permission for this workflow")
