"""Content-free pilot declarations. The authorized host must attest its own capabilities."""

import json
import os
from datetime import date
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
import session_policy

MARK = ".veridex-pilot"
FIELDS = set(
    "version role venue track cycle paper_type rules checked expires host model provider retention actions confidential host_authorized scale capabilities".split()
)


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def declaration(path):
    if not path:
        raise ValueError("Supply --permit with a current pilot declaration")
    path = Path(path)
    session_policy.check_source(path)
    if (
        os.name != "posix"
        or path.stat().st_mode & 0o077
        or path.stat().st_uid != os.getuid()
    ):
        raise ValueError("Use an owner-only permit on protected local storage")
    from astra_review import unique

    grant = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if (
        not isinstance(grant, dict)
        or set(grant) - {"authority", "revocation", "immediate_revocation"} != FIELDS
    ):
        raise ValueError("Invalid pilot declaration fields")
    for k in FIELDS - {
        "version",
        "host_authorized",
        "confidential",
        "actions",
        "capabilities",
    }:
        v = grant[k]
        if not isinstance(v, str) or not v.strip() or not v.isprintable():
            raise ValueError("Invalid permit field " + k)
    actions, caps = grant["actions"], grant["capabilities"]
    for name in ("authority", "revocation"):
        if grant["role"] == "assigned" or name in grant:
            if not isinstance(grant.get(name), str) or not grant[name].strip():
                raise ValueError(
                    "Document assigned review authority and revocation channel"
                )
    if type(grant.get("immediate_revocation", False)) is not bool:
        raise ValueError("Invalid revocation requirement")
    if (
        grant.get("immediate_revocation")
        and isinstance(actions, list)
        and "export" in actions
    ):
        raise ValueError("Disable file export under immediate revocation requirements")
    if (
        type(grant["version"]) is not int
        or grant["version"] != 1
        or grant["host_authorized"] is not True
        or type(grant["confidential"]) is not bool
        or grant["role"] not in ("author", "assigned")
        or grant["host"] not in ("codex", "claude-code", "opencode")
        or grant["retention"] not in ("session", "delete-after-review", "institutional")
        or not urlsplit(grant["rules"]).hostname
        or urlsplit(grant["rules"]).scheme != "https"
        or not date.fromisoformat(grant["checked"])
        <= date.today()
        <= date.fromisoformat(grant["expires"])
        or not isinstance(actions, list)
        or not all(isinstance(a, str) for a in actions)
        or "review" not in actions
        or set(actions)
        - {"review", "search", "snapshot", "migrate", "export", "delegate"}
        or not isinstance(caps, list)
        or not all(isinstance(c, str) for c in caps)
        or not {"protected-local", "cloud"} <= set(caps)
        or (grant["role"] == "assigned" and not grant["confidential"])
        or (grant["confidential"] and set(actions) & {"search", "delegate"})
    ):
        raise ValueError("Pilot permission denied, expired or incompatible")
    if "delegate" in actions and "fresh-context" not in caps:
        raise ValueError("Delegation requires fresh-context capability")
    if "blind-review" in caps and "delegate" not in actions:
        raise ValueError("Blind review requires authorized delegation")
    from assigned_policy import enforce
    enforce(grant)
    preview(grant)
    return grant


def bind(root, path, grant, sid):
    session_policy.check_permissions(root)
    info = dict(id=sid, permit=str(Path(path).absolute()), binding=digest(grant))
    (root / MARK).write_text(json.dumps(info), encoding="utf-8")


def authorize(root, operation="review"):
    """Read only a content-free locator and its external declaration before opening state."""
    session_policy.check_permissions(root)
    suspended = root / ".veridex-suspended"
    if suspended.exists() or suspended.is_symlink():
        raise ValueError("Pilot permission denied. Session suspended by operator.")
    session_policy.check_file(root, root / MARK)
    info = json.loads((root / MARK).read_text())
    if not isinstance(info, dict) or set(info) != {"id", "permit", "binding"}:
        raise ValueError("Invalid pilot locator")
    if not isinstance(info["permit"], str) or not Path(info["permit"]).is_absolute():
        raise ValueError("Invalid permit location")
    grant = declaration(info["permit"])
    if digest(grant) != info["binding"] or operation not in grant["actions"]:
        raise ValueError("Pilot authorization changed or operation denied")
    return info, grant


def preview(grant):
    from journals import JOURNALS, normalize, ALIASES
    from rating_scales import CONFERENCE_SCALES

    key = grant["scale"]
    if key == "unscored":
        rubric = {"type": "unscored"}
    elif key in CONFERENCE_SCALES and normalize(grant["venue"]) in (
        normalize(key),
        normalize(CONFERENCE_SCALES[key]["name"]),
    ):
        rubric = dict(
            type="conference reference, verify cycle",
            scores=CONFERENCE_SCALES[key]["scores"],
        )
    elif key in JOURNALS and ALIASES.get(normalize(grant["venue"])) == key:
        rubric = dict(type="project journal guidance", profile=JOURNALS[key])
    else:
        raise ValueError(
            "Venue and declared scale do not match. Use unscored for unavailable forms."
        )
    return dict(grant, rubric=rubric)
