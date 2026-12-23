"""Small, content-free authorization records and private session boundaries."""
from datetime import date
import json
import os


def intake(args):
    """Check declarations before touching a manuscript. Host authorization is external."""
    if args.assigned and not (args.confidential and args.contracts):
        raise ValueError("Assigned reviews require --contracts --confidential")
    if args.assigned and not args.policy:
        raise ValueError("Assigned reviews require a checked --policy record")
    if not args.policy:
        return None
    try:
        record = json.loads(args.policy.read_text(encoding="utf-8"))
        keys = {"role", "host_authorized", "actions", "checked", "retention"}
        if not isinstance(record, dict) or set(record) != keys:
            raise ValueError
        checked = date.fromisoformat(record["checked"])
        if checked > date.today() or record["host_authorized"] is not True:
            raise ValueError
        if record["role"] != ("assigned" if args.assigned else "author"):
            raise ValueError
        if record["retention"] not in ("session", "delete-after-review", "institutional"):
            raise ValueError
        actions = record["actions"]
        if not isinstance(actions, list) or set(actions) - {"review", "search", "upload"}:
            raise ValueError
        if "review" not in actions or (args.allow_search and "search" not in actions):
            raise ValueError
        if args.confidential and set(actions) != {"review"}:
            raise ValueError
    except (KeyError, TypeError, ValueError, OSError):
        raise ValueError("Policy is incomplete or does not authorize this review mode") from None
    from assigned_policy import enforce
    enforce(record)
    return record


def check_permissions(folder):
    if folder.is_symlink() or (os.name == "posix" and
            (folder.stat().st_mode & 0o777 != 0o700 or folder.stat().st_uid != os.getuid())):
        raise ValueError("Use an owner-only private session directory on protected storage")


def check_source(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Use a regular, unlinked private source file")


def check_file(root, path, *, new=False, internal=False):
    if new and not internal and (path.name.startswith(".") or path.name.casefold() in {
        "review_log.json", "paper.md", "steps.md", "steps.jsonl", "review.sqlite3", "review.sqlite3-wal", "review.sqlite3-shm", "review.sqlite3-journal"
    }):
        raise ValueError("Reserved session filename")
    if (path.is_symlink() or path.resolve().parent != root.resolve()
            or (new and path.exists())
            or (not new and (not path.is_file() or path.stat().st_nlink != 1))):
        raise ValueError("Use a regular file directly inside the session directory")


def retention(root):
    """Inventory files without revealing their contents or names. Never delete anything."""
    counts = dict(files=0, crops=0, superseded=0, previous=0, links=0, answer_files=0, plans=0)
    for path in root.rglob("*"):
        if path.is_symlink():
            counts["links"] += 1
        elif path.is_file():
            counts["files"] += 1
            counts["crops"] += int(path.match("panel-*.png"))
            if path.suffix == ".json" and path.name != "review_log.json" and path.stat().st_size <= 32 * 1024**2:
                try:
                    item = json.loads(path.read_bytes())
                except (ValueError, OSError, RecursionError):
                    continue
                if isinstance(item, dict) and "plan" in item:
                    counts["answer_files"] += int("answers" in item)
                    counts["plans"] += int("tasks" in item)
        elif path.name.startswith(".superseded-"):
            counts["superseded"] += 1
    counts["previous"] = sum(p.name.startswith(root.name + ".previous-") and p.is_dir()
                             for p in root.parent.iterdir())
    return counts
