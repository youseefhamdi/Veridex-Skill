import json
import pytest
from test_session_store import pilot
from test_review_skill import cli
from test_review_skill import submit
import review_queue


def prepare(pilot, assertion="The baseline is 100 ms"):
    root, run = pilot
    run("read 1 5")
    run(
        f'add_claim --text "{assertion}" --section Results --claim_type method'
    )
    run(
        'update_claim --id C1 --status supported --reason "Baseline explicitly reported"'
    )
    submit(
        root,
        run,
        dict(
            types=["measurement"],
            contract=dict(sections=["results"], clauses=[], runs=[], objections=[]),
            sections=[
                dict(
                    section="results",
                    line=2,
                    quote="Baseline 100 ms",
                    relation="supports",
                )
            ],
            alternatives=[
                dict(explanation="different baseline", test="check workload")
            ],
        ),
    )
    run('outline --section summary --content "Timing study"')
    run(
        'outline --section strengths --content "The baseline timing is explicit" --claims C1'
    )
    run(
        'verify S1 C1 --line 2 --quote "Baseline 100 ms" --challenge units --rationale matched --verdict supported'
    )
    run("step --target C1 --why baseline --action compare --found matched")
    run('no_weakness --reason "Only the reporting of baseline timing was assessed"')
    run(f"reserve --budget 0 --output {root}/task.json")
    packet = json.loads((root / "task.json").read_text())
    return packet["key"], {
        k: dict(status="supported", finding="Baseline timing is explicit", spans=[])
        for k in packet["tasks"]
    }


def test_batches_and_export(pilot):
    root, run = pilot
    key, rows = prepare(pilot)
    reply = root / "reply.json"
    cmd = f"handoff stage {key['attempt']} --reply {reply}"
    first = next(iter(rows))
    reply.write_text(json.dumps(dict(key=key, answers={first: rows.pop(first)})))
    assert "staged" in run(cmd)
    assert not json.loads(run("resume"))["complete"]
    reply.write_text(json.dumps(dict(key=key, answers=rows)))
    assert "accepted" in run(cmd)
    assert "duplicate" in run(cmd)
    run('decision --abstain --confidence low --reason "Limited scope"')
    run("finalize", "proofread")
    run(f"proofread --output {root}/proof.json")
    plan = json.loads((root / "proof.json").read_text())
    checks = {
        k: dict(
            supported=True,
            references=plan["references"],
            reason="Verified against Results",
        )
        for k in plan["statements"]
    }
    timing_support(plan, checks)
    (root / "proofed.json").write_text(json.dumps(dict(plan=plan, checks=checks)))
    run(f"proofread --reply {root}/proofed.json")
    assert json.loads(run("resume"))["export_allowed"]
    run("finalize")
    run("finalize")
    files = list(root.glob("review.r*.md"))
    assert len(files) == 1 and "No substantiated weakness" in files[0].read_text()
    run("reopen")
    run("finalize", "Stale host review")


def test_lost_receipt(pilot):
    root, run = pilot
    key, rows = prepare(pilot)
    attempt = key["attempt"]
    run(f"handoff unknown {attempt}")
    run(f"reserve --budget 0 --output {root}/new.json", "pending")
    run(f"reserve --budget 1 --retry {attempt} --output {root}/new.json", "same unknown")
    run(f"reserve --budget 0 --retry {attempt} --output {root}/new.json")
    reply = root / "reply.json"
    reply.write_text(json.dumps(dict(key=key, answers=rows)))
    run(f"handoff stage {attempt} --reply {reply}", "Closed")
    new = json.loads((root / "new.json").read_text())["key"]
    assert new["assignment"] == key["assignment"]
    run(f"handoff cancel {new['attempt']}")
    assert review_queue.status(cli.load_log(root))["cancelled"] == 1


def test_reopen_ignores_late_reply(pilot):
    root, run = pilot
    key, rows = prepare(pilot)
    run("reopen")
    path = root / "late.json"
    path.write_text(json.dumps(dict(key=key, answers=rows)))
    run(f"handoff stage {key['attempt']} --reply {path}", "Stale investigation")
    assert not cli.load_log(root).audit.get("host_review")


def test_export_retry_after_failed_replace(pilot, monkeypatch):
    import session_store

    root, run = pilot
    log = cli.load_log(root)
    with monkeypatch.context() as m:

        def failed(*args):
            raise OSError("simulated interruption")

        m.setattr(session_store.os, "replace", failed)
        with pytest.raises(OSError):
            session_store.publish(root, log, "review.md", "synthetic")
    after = cli.load_log(root)
    name = session_store.publish(root, after, "review.md", "synthetic")
    assert after._session == log._session and (root / name).read_text().endswith(
        "synthetic"
    )


def test_concurrent_delivery(pilot):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from types import SimpleNamespace

    root, run = pilot
    key, rows = prepare(pilot)
    path = root / "reply.json"
    path.write_text(json.dumps(dict(key=key, answers=rows)))
    args = SimpleNamespace(action="stage", attempt=key["attempt"], reply=path)
    barrier = Barrier(2)

    def deliver():
        log = cli.load_log(root)
        barrier.wait(timeout=15)
        try:
            return review_queue.update(log, root, args)
        except ValueError as exc:
            assert "Stale session revision" in str(exc)
            return "stale"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: deliver(), range(2)))
    assert sorted(results) == ["accepted", "stale"]
    current = cli.load_log(root)
    assert review_queue.status(current)["accepted"] == 1
    assert review_queue.update(current, root, args) == "duplicate"
    assert current._steps == cli.load_log(root)._steps


def test_unsupported_report_clause(pilot):
    root, run = pilot
    key, rows = prepare(pilot)
    path = root / "reply.json"
    path.write_text(json.dumps(dict(key=key, answers=rows)))
    run(f"handoff stage {key['attempt']} --reply {path}")
    run('decision --abstain --confidence low --reason "Limited scope. No generalization."')
    run(f"proofread --output {root}/proof.json")
    plan = json.loads((root / "proof.json").read_text())
    assert "decision/2" in plan["statements"]
    checks = {
        k: dict(supported=k != "decision/2", references=plan["references"], reason="Checked")
        for k in plan["statements"]
    }
    path.write_text(json.dumps(dict(plan=plan, checks=checks)))
    run(f"proofread --reply {path}", "unsupported report statement")
    assert not json.loads(run("resume"))["export_allowed"]
    assert not list(root.glob("review.r*.md"))


def timing_support(plan, checks):
    checks["summary/1"]["support"] = {
        "S1/C1": {"anchor": plan["anchors"]["S1/C1"],
                  "inference": "The measured baseline duration establishes timing as the subject."}
    }


def verify_pilot_timing(root, run):
    from test_review_skill import verify
    def scored(cmd):
        if cmd.startswith("decision "):
            path = root / "impacts.json"
            path.write_text(json.dumps(dict(
                revision=json.loads(run("resume"))["revision"],
                rationale="Primary speedup overstated", stable=True,
                assessments={k:dict(alternative="throughput", resolution="Same latency units",
                                     could_reverse=False) for k in ("S1/N1","W1/C1")})))
            cmd += f" --impacts {path}"
        return run(cmd)
    verify(scored)
