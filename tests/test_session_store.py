"""Synthetic pilot sessions on permission-capable temporary storage."""

import json
import sqlite3
from pathlib import Path
from unittest.mock import patch
import pytest
from test_review_skill import session, cli, outline, verify
import session_store as store
import venue_policy


def permit(folder, **overrides):
    path = folder / "permit.json"
    data = dict(
        version=1,
        role="author",
        venue="ICML",
        track="main",
        cycle="2026",
        paper_type="research",
        rules="https://example.org/rules",
        checked="2026-01-01",
        expires="2099-01-01",
        host="codex",
        model="fixture",
        provider="fixture",
        retention="session",
        actions=["review", "export", "snapshot", "migrate"],
        capabilities=["protected-local", "cloud", "images"],
        scale="icml",
        host_authorized=True,
        confidential=False,
    )
    path.write_text(json.dumps(data | overrides))
    path.chmod(0o600)
    return path


@pytest.fixture
def pilot(tmp_path):
    grant = permit(tmp_path)
    root, run = session.__wrapped__(tmp_path)
    root.rename(tmp_path / "legacy")
    run(
        f"init {tmp_path}/source.md --contracts --conference icml --pilot --permit {grant}"
    )
    return root, run


def test_stale_and_rollback(pilot):
    root, run = pilot
    assert not (root / "review_log.json").exists()
    a, b = cli.load_log(root), cli.load_log(root)
    a.audit["one"] = 1
    cli.save_log(a, root)
    with pytest.raises(ValueError, match="Stale"):
        cli.save_log(b, root)
    assert cli.load_log(root).audit["one"] == 1
    with pytest.raises(OSError):
        with store.connection(root, True) as db:
            db.execute("DELETE FROM session")
            raise OSError("disk full")
    assert cli.load_log(root).audit["one"] == 1


def test_legacy_stale_and_archive_failure(session):
    root, run = session
    a, b = cli.load_log(root), cli.load_log(root)
    a.audit["change"] = 1
    cli.save_log(a, root)
    with pytest.raises(ValueError, match="Stale"):
        cli.save_log(b, root)
    outline(run)
    verify(run)
    run("finalize")
    before = (root / "review.md").read_bytes()
    log = cli.load_log(root)
    log.audit["decision"]["reason"] = "revision"
    with (
        patch.object(cli.os, "replace", side_effect=OSError("disk full")),
        pytest.raises(OSError),
    ):
        cli.save_log(log, root)
    assert (root / "review.md").read_bytes() == before


def test_revocation_before_open(pilot, tmp_path):
    root, run = pilot
    permit(tmp_path, host_authorized=False)
    with patch.object(sqlite3, "connect", side_effect=AssertionError("protected read")):
        for cmd in [
            "resume",
            "show",
            "finalize",
            "retention",
            "snapshot --destination x",
        ]:
            run(cmd, "permission denied")


def test_snapshot_restore(pilot, tmp_path):
    root, run = pilot
    run("step --target C1 --why test --action check --found scoped")
    run(f"snapshot --destination {tmp_path}/snap")
    snap = tmp_path / "snap"
    with patch.object(
        cli.sys,
        "argv",
        [
            "review_cli.py",
            "--dir",
            str(snap),
            "restore",
            "--destination",
            str(tmp_path / "restored"),
        ],
    ):
        cli.main()
    log = cli.load_log(tmp_path / "restored")
    assert log._steps[0]["step"] == 1 and log.audit["generation"] == 1
    assert "decision" not in log.audit


def test_migration(session, tmp_path):
    root, run = session
    run(f"init {tmp_path}/source.md --conference icml --contracts --force")
    root.chmod(0o700)
    run("read 1 5")
    dst = tmp_path / "new"
    original = (root / "review_log.json").read_bytes()
    run(f"migrate --permit {permit(tmp_path)} --destination {dst}")
    assert (
        cli.load_log(dst)._session
        and (root / "review_log.json").read_bytes() == original
    )
    assert not (dst / "review_log.json").exists()


def test_denial_in_child(pilot, tmp_path):
    from benchmarks.review_skill.validation.privacy import denied_read_probe

    root, _ = pilot
    permit(tmp_path, host_authorized=False)
    assert denied_read_probe(root, cli.__file__)["denied"]


def test_private_pilot(session, tmp_path):
    root, run = session
    root.rename(tmp_path / "legacy")
    grant = permit(tmp_path, confidential=True, role="assigned", authority="fixture editor", revocation="fixture permit")
    run(
        f"init missing.pdf --pilot --contracts --confidential --assigned --conference icml --permit {grant}",
        "Assigned review blocked",
    )
    assert not root.exists()
    grant = permit(tmp_path, confidential=True)
    run(f"init {tmp_path}/source.md --pilot --contracts --confidential --conference icml --permit {grant}")
    run(
        f"reserve --role specialist --question C1 --output {root}/out.json",
        "not authorized",
    )
    assert not (root / "out.json").exists()
    run("second_pass --allow-upload", "reserved host handoff")
    assert "Synthetic" not in run("receipt")


def test_invalid_grant_before_paper(session, tmp_path):
    root, run = session
    root.rename(tmp_path / "legacy")
    grant = permit(tmp_path, host_authorized=False)
    run(
        f"init missing.pdf --pilot --contracts --conference icml --permit {grant}",
        "permission denied",
    )
    assert not root.exists()
