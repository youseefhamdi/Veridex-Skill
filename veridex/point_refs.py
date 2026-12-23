"""Match task references against point identifiers by whole slash segments."""

from collections.abc import Iterable


def affected_task(task: str, points: Iterable[str]) -> bool:
    """Return True if a whole slash-delimited segment of task is in points.

    Nested paths such as ``challenge/S1/N1`` and ``clause/W2/3`` are checked
    segment by segment. Identifiers spanning slash boundaries are also matched
    against complete path slices. Matching is exact and case-sensitive, so
    ``W2`` does not match ``W20``.
    """
    if not task or not points:
        return False
    raw = (points,) if isinstance(points, str) else points
    ids = {str(point).strip() for point in raw}
    ids.discard("")
    if not ids:
        return False
    parts = [part.strip() for part in task.split("/") if part.strip()]
    if any(part in ids for part in parts):
        return True
    path = "/" + "/".join(parts) + "/"
    return any("/" in ident and f"/{ident}/" in path for ident in ids)
