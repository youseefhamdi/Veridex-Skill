"""Explicit, non-destructive pilot migration and offline snapshot recovery."""

from pathlib import Path
import json
import shutil
import sqlite3
import tempfile
import audit
import session_policy
import session_store as store
import venue_policy as policy


def linked_sources(log):
    for checks in log.audit.get("science", {}).values():
        for record in checks.values():
            for ref in record.get("files", {}).values():
                yield ref, "path"
    for rows in log.audit.get("literature", {}).values():
        for ref in rows:
            if ref.get("source_path") and not ref.get("superseded"):
                yield ref, "source_path"


def rebind_assets(log, root, manifest):
    """Only relocate previously authorized public originals with identical bytes."""
    from hashlib import sha256
    from astra_review import unique

    if log.audit.get("confidential"):
        raise ValueError("Confidential linked inputs must remain session-local")
    session_policy.check_source(manifest)
    mapping = json.loads(manifest.read_text(), object_pairs_hook=unique)
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("Supply an object mapping original digests to absolute paths")
    used = set()
    for ref, field in linked_sources(log):
        digest = ref["sha256"]
        if digest not in mapping or Path(ref[field]).parent.resolve() == root.resolve():
            continue
        value = mapping[digest]
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError("Require an absolute replacement path")
        path = Path(value)
        session_policy.check_source(path)
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Replacement digest mismatch")
        ref[field] = str(path)
        used.add(digest)
    if used != set(mapping):
        raise ValueError("Unknown or session-local replacement digest")


def copy_assets(root, staged, log):
    for name in ("paper.md", ".confidential", ".gitignore"):
        path = root / name
        if name == ".confidential":
            if path.exists() or path.is_symlink():
                session_policy.check_marker(root, path)
                shutil.copyfile(path, staged / name)
                (staged / name).chmod(0o600)
        elif path.exists():
            session_policy.check_file(root, path)
            shutil.copyfile(path, staged / name)
    for checks in log.audit.get("science", {}).values():
        for record in checks.values():
            for ref in record.get("files", {}).values():
                path = Path(ref["path"])
                if path.parent.resolve() == root.resolve():
                    session_policy.check_file(root, path)
                    if not (staged / path.name).exists():
                        shutil.copyfile(path, staged / path.name)
                elif log.audit.get("confidential"):
                    raise ValueError("Confidential science inputs must be local")
                from hashlib import sha256

                if sha256(path.read_bytes()).hexdigest() != ref["sha256"]:
                    raise ValueError("Science input changed")
    for ref, field in linked_sources(log):
        if field != "source_path":
            continue
        path = Path(ref[field])
        from hashlib import sha256

        if path.parent.resolve() == root.resolve():
            session_policy.check_file(root, path)
            if not (staged / path.name).exists():
                shutil.copyfile(path, staged / path.name)
        elif log.audit.get("confidential"):
            raise ValueError("Confidential literature inputs must be local")
        session_policy.check_source(path)
        if sha256(path.read_bytes()).hexdigest() != ref["sha256"]:
            raise ValueError("Literature input changed")
    for item in log.audit.get("inventory", {}).get("sources", {}).values():
        if item:
            name = item["file"]
            session_policy.check_file(root, root / name)
            if not (staged / name).exists():
                shutil.copyfile(root / name, staged / name)
            from hashlib import sha256

            if sha256((staged / name).read_bytes()).hexdigest() != item["digest"]:
                raise ValueError("Supplement changed during transfer")
    for item in log.audit.get("dossiers", {}).values():
        for name in item.get("files", {}):
            session_policy.check_file(root, root / name)
            if not (staged / name).exists():
                shutil.copyfile(root / name, staged / name)
    if (root / "pages").is_symlink():
        raise ValueError("Cannot migrate a linked page directory")
    if "pdf_path" not in log.audit:
        for page in log.audit["pages"]:
            source = audit.image_path(root, page)
            session_policy.check_file(root / "pages", source)
            (staged / "pages").mkdir(exist_ok=True, mode=0o700)
            shutil.copyfile(source, staged / "pages" / source.name)
    for f in (root / "pages").glob("panel-*.png"):
        session_policy.check_file(root / "pages", f)
        from hashlib import sha256

        if f.stem != "panel-" + sha256(f.read_bytes()).hexdigest():
            raise ValueError("Panel digest mismatch")
        (staged / "pages").mkdir(exist_ok=True, mode=0o700)
        shutil.copyfile(f, staged / "pages" / f.name)
    audit.source(log, staged)
    audit.check_cache(log, staged)
    import review_scope, dossier

    review_scope.tasks(log, staged)
    for key, data in log.audit.get("dossiers", {}).items():
        if next(dossier.changed(staged, key, data), None):
            raise ValueError("Invalid evidence asset")


def transfer(root, dest, args, legacy_loader):
    if dest.exists() or dest.is_symlink() or root.resolve() in dest.resolve().parents:
        raise ValueError("Choose a new sibling directory outside the original session")
    session_policy.check_parent(dest)
    upgrading = args.command == "upgrade"
    version = 1 if upgrading else store.VERSION
    legacy = args.command == "migrate"
    restoring = args.command == "restore"
    if restoring != (root / ".snapshot").exists():
        raise ValueError("Restore only a snapshot")
    if legacy:
        grant = policy.declaration(args.permit)
        if "migrate" not in grant["actions"] or store.pilot(root):
            raise ValueError("Legacy migration not authorized")
        session_policy.check_permissions(root)
        session_policy.check_file(root, root / "review_log.json")
        marker = root / ".confidential"
        marked = marker.exists() or marker.is_symlink()
        if marked:
            session_policy.check_marker(root, marker)
        if marked != grant["confidential"]:
            raise ValueError("Legacy privacy mode mismatch")
        log = legacy_loader(root)
        permit = args.permit
        if (
            not log.audit.get("contracts")
            or grant["confidential"] != bool(log.audit.get("confidential"))
            or grant["scale"] != log.conference
            or log.audit.get("policy", {}).get("role", "author") != grant["role"]
        ):
            raise ValueError(
                "Require matching venue, role and confidentiality for a contract session"
            )
        steps = root / "steps.jsonl"
        if steps.exists():
            session_policy.check_file(root, steps)
        rows = (
            [json.loads(s) for s in steps.read_text().splitlines()]
            if steps.exists()
            else []
        )
    else:
        info, grant = policy.authorize(root, "snapshot")
        if (restoring or upgrading) and "migrate" not in grant["actions"]:
            raise ValueError("Restore requires migration permission")
        permit = info["permit"]
        log = store.load(root, version=version)
    session_policy.check_parent(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staged = Path(tmp) / "session"
        staged.mkdir(mode=0o700)
        session_policy.check_permissions(staged)
        replacement = getattr(args, "pdf", None)
        manifest = getattr(args, "assets", None)
        assets = log.model_copy(deep=True) if manifest or replacement else log
        if manifest:
            rebind_assets(assets, root, manifest)
        if replacement is not None:
            if not restoring or not log.audit.get("pdf_path"):
                raise ValueError("PDF rebinding requires a PDF snapshot")
            session_policy.check_source(
                replacement, strict=bool((assets if manifest or replacement else log).audit.get("confidential"))
            )
            assets.audit["pdf_path"] = str(replacement.absolute())
            audit.pdf_bytes(assets.audit)
        copy_assets(root, staged, assets)
        if legacy:
            # Preserve source indexing and restrictions. Unknown derived fields
            # belong in history and cannot satisfy a new review.
            keep = {"source", "pdf", "pdf_path", "pages", "displays", "textless_pages",
                    "confidential", "rigorous", "contracts"}
            history = {k: val for k, val in log.audit.items() if k not in keep}
            history_digest = policy.digest(history)
            log.audit = {k: val for k, val in log.audit.items() if k in keep}
            log.audit.update(legacy_history=history, legacy_history_digest=history_digest,
                             checks={}, visuals={}, spans=[], literature={}, math={}, exports=[])
            log.audit["policy"] = grant
            log.audit["allow_search"] = False
            store.create(staged, permit, grant, log.model_dump(), rows)
        else:
            policy.bind(staged, permit, grant, info["id"])
            with store.connection(root, operation="snapshot", version=version) as src:
                (staged / store.DB).touch(mode=0o600)
                dst = sqlite3.connect(staged / store.DB)
                try:
                    src.backup(dst)
                    if upgrading:
                        store.create_ledger(dst)
                        dst.execute("UPDATE session SET version=?", (store.VERSION,))
                        dst.commit()
                    if dst.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                        raise ValueError("Snapshot integrity check failed")
                finally:
                    dst.close()
            with store.connection(staged, True) as db:
                if (
                    db.execute("SELECT rev FROM session").fetchone()[0]
                    != log._session[1]
                ):
                    raise ValueError("Source changed during backup")
                db.execute("UPDATE session SET report=NULL,digest=NULL")
            if not restoring and not upgrading:
                (staged / ".snapshot").touch()
        restored = store.load(staged)
        if (
            len(restored._steps) != len(rows if legacy else log._steps)
            or restored.model_dump() != log.model_dump()
        ):
            raise ValueError("Migration verification failed")
        if legacy and (
            policy.digest(restored.audit.get("legacy_history")) != history_digest
            or restored._steps != rows
        ):
            raise ValueError("Historical migration mismatch")
        changed = replacement is not None
        if changed:
            restored.audit["pdf_path"] = assets.audit["pdf_path"]
        if manifest:
            for field in ("literature", "science"):
                if field in assets.audit:
                    restored.audit[field] = assets.audit[field]
            changed = True
        if not legacy and (
            restored._steps != log._steps or restored._queue != log._queue
        ):
            raise ValueError("Snapshot history mismatch")
        for ref, field in linked_sources(restored):
            path = Path(ref[field])
            if path.parent.resolve() == root.resolve():
                from hashlib import sha256

                if (
                    sha256((staged / path.name).read_bytes()).hexdigest()
                    != ref["sha256"]
                ):
                    raise ValueError("Copied input digest mismatch")
                ref[field] = str(dest.resolve() / path.name)
                changed = True
        if changed:
            store.commit(staged, restored)
        if restoring or upgrading:
            import review_queue

            if upgrading:
                restored.audit["upgrade_history"] = {
                    k: restored.audit.pop(k)
                    for k in ("host_review", "proofread", "decision", "journal")
                    if k in restored.audit
                }
                for row in restored._queue.values():
                    if row["state"] in review_queue.ACTIVE:
                        row["state"] = "unknown"

            review_queue.reopen(restored, staged)
            # A restored session is a separate branch. Old receipts cannot target it.
            import uuid

            new_id = uuid.uuid4().hex
            with store.connection(staged, True) as db:
                db.execute("DELETE FROM operations")
                db.execute("UPDATE session SET id=?", (new_id,))
            policy.bind(staged, permit, grant, new_id)
            store.load(staged)
        if policy.declaration(permit) != grant:
            raise ValueError("Permission changed")
        if not legacy:
            with store.connection(root, operation="snapshot", version=version) as db:
                if (
                    db.execute("SELECT rev FROM session").fetchone()[0]
                    != log._session[1]
                ):
                    raise ValueError("Source changed during transfer")
        session_policy.check_parent(dest)
        staged.rename(dest)
