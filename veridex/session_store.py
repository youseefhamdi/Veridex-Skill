"""Commit session state, steps, staged replies and current report in a single SQLite transaction."""

from contextlib import contextmanager
from pathlib import Path
from hashlib import sha256
import json
import os
import sqlite3
import tempfile
import uuid
from datetime import date
from contextvars import ContextVar

import session_policy
import venue_policy as policy

DB = "review.sqlite3"
VERSION = 2
mutation = ContextVar("veridex_mutation", default=None)


def create_ledger(db):
    db.execute(
        "CREATE TABLE operations(id TEXT PRIMARY KEY, payload TEXT NOT NULL, revision INTEGER NOT NULL)"
    )


def replay(db, request):
    uid, payload, expected = request
    row = db.execute(
        "SELECT payload,revision FROM operations WHERE id=?", (uid,)
    ).fetchone()
    if row:
        if row[0] != payload:
            raise ValueError("Conflicting operation ID")
        return row[1]
    if db.execute("SELECT rev FROM session").fetchone()[0] != expected:
        raise ValueError("Stale session revision. Reload before retrying.")


class Replayed(Exception):
    """Another writer committed this same request after the initial lookup."""


@contextmanager
def request(root, args):
    uid = getattr(args, "mutation_id", None)
    rev = getattr(args, "expected_revision", None)
    if uid is None and rev is None:
        yield None
        return
    if (
        not uid
        or len(uid) > 128
        or not uid.isprintable()
        or rev is None
        or rev < 0
        or not root
        or not pilot(root)
    ):
        raise ValueError("Supply a pilot mutation ID and expected revision together")
    info, grant = policy.authorize(root)
    fields = {}
    for name, value in vars(args).items():
        if isinstance(value, date):
            value = value.isoformat()
        if isinstance(value, Path):
            if name == "source_file" and not grant["confidential"]:
                session_policy.check_source(value)
            else:
                session_policy.check_file(root, value)
            value = [str(value.absolute()), sha256(value.read_bytes()).hexdigest()]
        fields[name] = value
    op = (uid, policy.digest([info["id"], fields]), rev)
    with connection(root) as db:
        result = replay(db, op)
    token = mutation.set(op)
    try:
        yield result
    finally:
        mutation.reset(token)


def pilot(root):
    return any(
        (root / name).exists() or (root / name).is_symlink()
        for name in (policy.MARK, DB)
    )


@contextmanager
def connection(root, write=False, create=False, operation="review", version=VERSION):
    info, grant = policy.authorize(root, operation)
    path = root / DB
    session_policy.check_file(root, path, new=create, internal=True)
    for suffix in ("-journal", "-wal", "-shm"):
        side = root / (DB + suffix)
        if side.exists() or side.is_symlink():
            session_policy.check_file(root, side)
    if create:
        path.touch(mode=0o600, exist_ok=False)
    if path.stat().st_mode & 0o077:
        raise ValueError("Use an owner-only pilot database")
    con = sqlite3.connect(
        path.absolute().as_uri() + "?mode=rw", uri=True, timeout=3, isolation_level=None
    )
    try:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA synchronous=FULL")
        if (
            con.execute("PRAGMA journal_mode").fetchone()[0] != "delete"
            or con.execute("PRAGMA synchronous").fetchone()[0] != 2
            or con.execute("PRAGMA foreign_keys").fetchone()[0] != 1
        ):
            raise ValueError("Unsupported database settings")
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if not create:
            row = con.execute("SELECT id, binding, version FROM session").fetchone()
            if row != (info["id"], info["binding"], version):
                raise ValueError("Incompatible session identity or policy")
        yield con
        if write:
            if policy.authorize(root, operation)[0] != info:
                raise ValueError("Permission changed during operation")
            con.commit()
    finally:
        con.close()


def create(root, permit, grant, data, steps=()):
    sid = uuid.uuid4().hex
    policy.bind(root, permit, grant, sid)
    with connection(root, True, True) as db:
        db.execute(
            "CREATE TABLE session(id TEXT PRIMARY KEY,binding TEXT,version INTEGER,rev INTEGER,body TEXT,report TEXT,digest TEXT)"
        )
        db.execute("CREATE TABLE steps(n INTEGER PRIMARY KEY,body TEXT NOT NULL)")
        db.execute("CREATE TABLE queue(id TEXT PRIMARY KEY,body TEXT NOT NULL)")
        db.execute("CREATE TABLE step_operations(token TEXT PRIMARY KEY,body TEXT NOT NULL)")
        create_ledger(db)
        db.execute(
            "INSERT INTO session VALUES(?,?,2,0,?,NULL,NULL)",
            (sid, policy.digest(grant), json.dumps(data)),
        )
        for n, step in enumerate(steps, 1):
            if step.get("step") != n:
                raise ValueError("Invalid legacy step sequence")
            db.execute("INSERT INTO steps VALUES(?,?)", (n, json.dumps(step)))


@contextmanager
def publication_lock(root):
    """Serialize publication and recovery. POSIX pilot sessions only."""
    import fcntl

    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd
    finally:
        os.close(fd)


def recover_publication(root, fd):
    # A hard link identifies our exact inode even across a process crash.
    # Never remove an unrelated target that reused the same pathname.
    prefix = ".veridex-pending-" + policy.authorize(root, "export")[0]["id"] + "-"
    for pending in root.glob(prefix + "*.md"):
        if pending.is_symlink() or not pending.is_file():
            raise ValueError("Invalid pending publication")
        target = root / pending.name.removeprefix(prefix)
        if not pending.read_bytes().startswith(b"<!-- Veridex revision "):
            raise ValueError("Unrecognized publication marker")
        if not target.is_symlink() and target.exists() and pending.samefile(target):
            target.unlink()
        pending.unlink()
        os.fsync(fd)


def load(root, *, version=VERSION):
    from reviewer_memory import ReviewLog

    policy.authorize(root)
    marker = root / ".confidential"
    marked = marker.exists() or marker.is_symlink()
    if marked:
        session_policy.check_marker(root, marker)
    if any(root.glob(".veridex-pending-*.md")):
        with publication_lock(root) as fd:
            policy.authorize(root, "export")
            recover_publication(root, fd)

    with connection(root, version=version) as db:
        sid, rev, body = db.execute("SELECT id,rev,body FROM session").fetchone()
        if policy.authorize(root)[0]["id"] != sid:
            raise ValueError("Session identity changed")
        try:
            log = ReviewLog.model_validate_json(body)
        except Exception:
            raise ValueError("Invalid session state") from None
        log._permit = policy.authorize(root)[1]
        if log.audit.get("policy") != log._permit:
            raise ValueError("Session policy mismatch")
        if bool(log.audit.get("confidential")) != log._permit["confidential"]:
            raise ValueError("Confidentiality mismatch")
        if log._permit["confidential"] and not marked:
            raise ValueError("Restore the missing confidential session marker")
        expected = log.audit.get("legacy_history_digest")
        if expected and policy.digest(log.audit.get("legacy_history")) != expected:
            raise ValueError("Migrated history integrity mismatch")
        log._session = (sid, rev)
        log._steps = [
            json.loads(s) for (s,) in db.execute("SELECT body FROM steps ORDER BY n")
        ]
        log._queue = {
            k: json.loads(s) for k, s in db.execute("SELECT id,body FROM queue")
        }
        try:
            stored = {
                k: json.loads(v)
                for k, v in db.execute("SELECT token,body FROM step_operations")
            }
        except sqlite3.OperationalError:
            stored = {}
        legacy = log.audit.get("step_operations")
        if isinstance(legacy, dict):
            stored = {**legacy, **stored}
        log._step_operations = stored
        return log


def commit(root, log, *, step=None, report=None):
    sid, rev = log._session
    with connection(
        root, True, operation="export" if report is not None else "review"
    ) as db:
        op = mutation.get()
        if op and (prior := replay(db, op)) is not None:
            raise Replayed(prior)
        if db.execute("SELECT id,rev FROM session").fetchone() != (sid, rev):
            raise ValueError("Stale session revision. Reload before retrying.")
        saved = json.loads(db.execute("SELECT body FROM session").fetchone()[0])[
            "audit"
        ]
        for field in ("legacy_history", "legacy_history_digest"):
            if log.audit.get(field) != saved.get(field):
                raise ValueError("Migrated history is immutable")
        if step is not None:
            db.execute(
                "INSERT INTO steps VALUES(?,?)", (step["step"], json.dumps(step))
            )
        db.execute(
            "CREATE TABLE IF NOT EXISTS step_operations(token TEXT PRIMARY KEY,body TEXT NOT NULL)"
        )
        operations = getattr(log, "_step_operations", None)
        if isinstance(operations, dict):
            db.executemany(
                "INSERT OR REPLACE INTO step_operations VALUES(?,?)",
                ((token, json.dumps(value)) for token, value in operations.items()),
            )
        db.executemany(
            "INSERT OR REPLACE INTO queue VALUES(?,?)",
            ((k, json.dumps(v, allow_nan=False)) for k, v in log._queue.items()),
        )
        checksum = sha256(report.encode()).hexdigest() if report is not None else None
        if log.audit.get("policy") != policy.authorize(root)[1]:
            raise ValueError("Session policy mismatch")
        uid, payload = (
            op[:2]
            if op
            else (
                uuid.uuid4().hex,
                policy.digest([sid, rev, log.model_dump_json(), step, checksum]),
            )
        )
        db.execute("INSERT INTO operations VALUES(?,?,?)", (uid, payload, rev + 1))
        db.execute(
            "UPDATE session SET rev=rev+1,body=?,report=?,digest=?",
            (log.model_dump_json(), report, checksum),
        )
    log._session = sid, rev + 1
    if step is not None:
        log._steps.append(step)


def publish(root, log, filename, text):
    policy.authorize(root, "export")
    if Path(filename).name != filename or filename.startswith(".veridex-pending-"):
        raise ValueError("Invalid report filename")
    with publication_lock(root) as fd:
        policy.authorize(root, "export")
        recover_publication(root, fd)
        return _publish(root, log, filename, text, fd)


def _publish(root, log, filename, text, fd):
    """A failed materialization leaves the committed body available for retry."""
    sid, rev = log._session
    with connection(root, operation="export") as db:
        row = db.execute(
            "SELECT report FROM session WHERE id=? AND rev=?", (sid, rev)
        ).fetchone()
    if not row:
        raise ValueError("Stale session revision")

    def stamped(revision):
        return f"<!-- Veridex revision {revision} -->\n" + text

    if row[0] != stamped(rev):
        proof = log.audit.get("proofread")
        if proof:
            if proof.get("publication_revision") != rev:
                raise ValueError("Proofread the current revision before publication")
            proof["publication_revision"] = rev + 1
        try:
            commit(root, log, report=stamped(rev + 1))
        except Exception:
            if proof:
                proof["publication_revision"] = rev
            raise
    text = stamped(log._session[1])
    rev = log._session[1]
    name = f"{filename[:-3]}.r{rev}.md"
    path = root / name
    pending = root / (".veridex-pending-" + sid + "-" + name)
    temporary = None
    identity = None
    try:
        with connection(root, True, operation="export") as db:
            if db.execute("SELECT id,rev,digest FROM session").fetchone() != (
                sid,
                rev,
                sha256(text.encode()).hexdigest(),
            ):
                raise ValueError("Stale report")
            if path.is_symlink():
                raise ValueError("Invalid export target")
            if path.exists():
                session_policy.check_file(root, path)
                if path.read_bytes() != text.encode() or path.stat().st_mode & 0o077:
                    raise ValueError("Existing export differs from verified revision")
                return name
            with tempfile.NamedTemporaryFile(dir=root, delete=False) as f:
                temporary = Path(f.name)
                identity = os.fstat(f.fileno())
                f.write(text.encode())
                f.flush()
                os.fsync(f.fileno())
            if temporary.read_bytes() != text.encode():
                raise ValueError("Export verification failed")
            if policy.authorize(root, "export")[1] != log._permit:
                raise ValueError("Permission changed before publication")
            os.link(temporary, pending)
            os.fsync(fd)
            os.replace(temporary, path)
            os.fsync(fd)
            if path.read_bytes() != text.encode():
                raise ValueError("Published report mismatch")
        with connection(root, True, operation="export") as db:
            if db.execute("SELECT id,rev FROM session").fetchone() != (sid, rev):
                raise ValueError("Publication superseded")
            policy.authorize(root, "export")
            pending.unlink()
            os.fsync(fd)
    except BaseException:
        # The filesystem rename is outside SQLite rollback. Only remove
        # this call's inode, never another writer's successful publication.
        if identity is not None:
            try:
                if os.path.samestat(identity, path.lstat()):
                    path.unlink()
            except FileNotFoundError:
                pass
        raise
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        if (
            identity is not None
            and pending.exists()
            and os.path.samestat(identity, pending.lstat())
        ):
            pending.unlink()
    return name
