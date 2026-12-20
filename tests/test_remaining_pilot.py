"""Boundary cases following the first Goldfish resolution."""

from hashlib import sha256
from itertools import combinations
import json
from unittest.mock import patch

import pytest
from test_session_store import permit, pilot as pilot
from test_review_skill import cli, outline, verify, session as session
from test_review_queue import prepare
from test_goldfish_resolution import stage
import host_review
import session_store


def test_cover_favors_new_weakness_at_ceiling():
    items = [("fixed", 500, 3, "W1"), ("repeat", 1, 100, "W1"), ("new", 1, 1, "W2")]
    assert host_review.pilot_cover(items, 1, {"fixed"}) == ((2, 2, 4), ("fixed", "new"))
    for n in range(6):
        tasks = items + [("extra", 2, 6, "S1"), ("next", 3, 14, "W3")]

        def score(rows):
            pts = {row[3] for row in rows}
            return (
                sum(p.startswith("W") for p in pts),
                len(pts),
                sum(row[2] for row in rows),
            )

        possible = [
            score([tasks[0], *group])
            for size in range(len(tasks))
            for group in combinations(tasks[1:], size)
            if sum(t[1] for t in group) <= n
        ]
        assert host_review.pilot_cover(tasks, n, {"fixed"})[0] == max(possible)


def test_single_question_reopens_while_other_receipt_unknown(session, tmp_path):
    root, run = session
    root.rename(tmp_path / "legacy")
    grant = permit(
        tmp_path,
        actions=["review", "export", "delegate"],
        capabilities=["cloud", "protected-local", "fresh-context"],
    )
    run(
        f"init {tmp_path}/source.md --contracts --conference icml --pilot --permit {grant}"
    )
    key, answers = prepare(session)
    assert "staged" in stage(root, run, key, {"S1/C1": answers["S1/C1"]})
    run(
        f"reserve --budget 0 --role specialist --question S1/C1 --output {root}/special.json"
    )
    attempt = json.loads((root / "special.json").read_text())["key"]["attempt"]
    run(f"handoff unknown {attempt}")
    run("reopen --question synthesis")
    assert json.loads(run("resume"))["assignments"]["unknown"] == 1
    run(f"reserve --budget 0 --output {root}/next.json")
    packet = json.loads((root / "next.json").read_text())
    assert (
        "S1/C1" not in packet["tasks"]
        and packet["tasks"]["synthesis"]["question_revision"] == 1
    )
    stage(root, run, key, answers, "Closed assignment")
    run("reopen --question missing", "current required task")


def test_scoped_reopen_drops_same_task(pilot):
    root, run = pilot
    key, answers = prepare(pilot)
    stage(root, run, key, {"S1/C1": answers["S1/C1"]})
    run("reopen --question S1/C1")
    run(f"reserve --budget 0 --output {root}/next.json")
    assert "S1/C1" in json.loads((root / "next.json").read_text())["tasks"]


def test_migrated_history_refuses_edits(session, tmp_path):
    root, run = session
    run(f"init {tmp_path}/source.md --conference icml --contracts --force")
    root.chmod(0o700)
    outline(run)
    verify(run)
    dest = tmp_path / "new"
    run(f"migrate --permit {permit(tmp_path)} --destination {dest}")
    log = cli.load_log(dest)
    log.audit["legacy_history"].clear()
    with pytest.raises(ValueError, match="immutable"):
        cli.save_log(log, dest)
    assert cli.load_log(dest).audit["legacy_history"]["decision"]


def test_restore_inputs(pilot, tmp_path):
    root, run = pilot
    log = cli.load_log(root)
    source = tmp_path / "original.txt"
    source.write_bytes(b"example")
    digest = sha256(source.read_bytes()).hexdigest()
    log.audit["literature"] = {"C1": [dict(source_path=str(source), sha256=digest)]}
    log.audit["science"] = {
        "C1": {"a": {"files": {"f": dict(path=str(source), sha256=digest)}}}
    }
    cli.save_log(log, root)
    snap = tmp_path / "snapshot"
    run(f"snapshot --destination {snap}")
    moved = source.rename(tmp_path / "new.txt")
    dest = tmp_path / "restored"
    manifest = tmp_path / "locations.json"
    manifest.write_text(json.dumps({digest: str(moved)}))

    def restore():
        with patch.object(
            cli.sys,
            "argv",
            [
                "review_cli.py",
                "--dir",
                str(snap),
                "restore",
                "--destination",
                str(dest),
                "--assets",
                str(manifest),
            ],
        ):
            cli.main()

    moved.write_bytes(b"different")
    with pytest.raises(SystemExit):
        restore()
    assert not dest.exists()
    moved.write_bytes(b"example")
    restore()
    audit = cli.load_log(dest).audit
    assert audit["literature"]["C1"][0]["source_path"] == str(moved)
    assert audit["science"]["C1"]["a"]["files"]["f"]["path"] == str(moved)


def test_suspended_session_blocks_reads_and_stale_publication(pilot):
    root, run = pilot
    log = cli.load_log(root)
    assert json.loads(run("suspend"))["suspended"]
    with patch.object(
        session_store.sqlite3, "connect", side_effect=AssertionError("protected open")
    ):
        run("resume", "suspended")
        with pytest.raises(ValueError, match="suspended"):
            session_store.publish(root, log, "review.md", "synthetic")
    assert not list(root.glob("review.r*.md"))


def test_suspension_waits_for_active_publication_lock(pilot):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    root, run = pilot
    waiting = Event()
    original = session_store.publication_lock

    def monitored(path):
        waiting.set()
        return original(path)

    with ThreadPoolExecutor(max_workers=1) as workers:
        with original(root):
            with patch.object(session_store, "publication_lock", monitored):
                result = workers.submit(run, "suspend")
                assert waiting.wait(10)
                assert not result.done()
                assert not (root / ".veridex-suspended").exists()
        assert json.loads(result.result(timeout=10))["suspended"]
    run("show", "suspended")


def test_same_label_still_requires_disposition(session, tmp_path):
    root, run = session
    root.rename(tmp_path / "legacy")
    grant = permit(
        tmp_path,
        actions=["review", "export", "delegate"],
        capabilities=["cloud", "protected-local", "fresh-context"],
    )
    run(
        f"init {tmp_path}/source.md --contracts --conference icml --pilot --permit {grant}"
    )
    key, answers = prepare(session)
    run(f"handoff cancel {key['attempt']}")
    run(
        f"reserve --budget 0 --role specialist --question S1/C1 --output {root}/opinion.json"
    )
    specialist = json.loads((root / "opinion.json").read_text())["key"]
    evidence = dict(line=2, quote="Baseline 100 ms")
    stage(
        root,
        run,
        specialist,
        {
            "S1/C1": dict(
                status="supported",
                finding="Timing only, not population inference",
                evidence=[evidence],
            )
        },
    )
    run(f"reserve --budget 0 --output {root}/self.json")
    current = json.loads((root / "self.json").read_text())["key"]
    stage(root, run, current, answers, "Resolve every specialist")
    answers["synthesis"]["resolutions"] = {
        specialist["assignment"]: dict(
            outcome="upheld",
            reason="Both agree about time only",
            impact="No population inference",
            **evidence,
        )
    }
    assert "accepted" in stage(root, run, current, answers)
