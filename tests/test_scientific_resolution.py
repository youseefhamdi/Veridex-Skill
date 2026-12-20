"""Acceptance scenarios from the scientific Goldfish review, synthetic inputs only."""

import json
from unittest.mock import patch
import pytest
from test_session_store import pilot as pilot, permit
from test_review_queue import prepare, timing_support
from test_goldfish_resolution import stage
from test_review_skill import cli
from benchmarks.review_skill.validation.continuity import score
import session_store as store
import discovery
import screening
import review_scope


def write(path, value):
    path.write_text(json.dumps(value))
    return path


def proof(root, run):
    run(f"proofread --output {root}/proof.json")
    plan = json.loads((root / "proof.json").read_text())
    checks = {
        k: dict(supported=True, references=v["references"], reason="Baseline checked")
        for k, v in plan["dependencies"].items()
    }
    return dict(plan=plan, checks=checks)


def test_blanket_approval_rejected(pilot):
    root, run = pilot

    def replace(cmd, *args):
        return run(
            cmd.replace("Timing study", "Higher regularization degraded accuracy"),
            *args,
        )

    key, rows = prepare((root, replace))
    stage(root, run, key, rows)
    run('decision --abstain --confidence low --reason "Limited scope"')
    record = proof(root, run)
    cmd = f"proofread --reply {root}/reply.json"
    write(root / "reply.json", record)
    run(cmd, "summary support")
    timing_support(record["plan"], record["checks"])
    record["checks"]["summary/1"]["support"]["S1/C1"]["anchor"] = {"line": 1}
    write(root / "reply.json", record)
    run(cmd, "summary support")
    run("finalize", "proofread")


def test_clause_dependencies(pilot):
    root, run = pilot
    prepare(pilot)
    log = cli.load_log(root)
    log.audit["decision"] = {}
    plan = dict(
        references=["S1/C1", "W1/C2"],
        decision="a",
        statements={"S1/1": "Baseline explicit", "draft/12": "- Baseline explicit"},
    )
    assert review_scope.clause_map(log, plan)["draft/12"]["references"] == ["S1/C1"]


def test_scored_review_requires_dispositions(pilot):
    root, run = pilot

    def scored(cmd, *args):
        if cmd.startswith("outline --section summary"):
            run("outline --section overall_score --content 4")
        return run(cmd, *args)

    key, rows = prepare((root, scored))
    stage(root, run, key, rows)
    reason = "The unresolved comparison could reverse my recommendation"
    cmd = f'decision --confidence low --reason "{reason}"'
    run(cmd, "--impacts")
    impact = dict(
        revision=json.loads(run("resume"))["revision"],
        rationale=reason,
        stable=True,
        assessments={
            "S1/C1": dict(
                alternative="Different population",
                resolution="Open",
                could_reverse=True,
            )
        },
    )
    path = write(root / "impact.json", impact)
    run(f"{cmd} --impacts {path}", "require abstention")
    assert not json.loads(run("resume"))["recommendation_available"]
    impact["rationale"] = "Both timings cover the same population"
    impact["assessments"]["S1/C1"].update(
        could_reverse=False, resolution="Compared populations"
    )
    write(path, impact)
    run(f'decision --confidence low --reason "{impact["rationale"]}" --impacts {path}')
    record = proof(root, run)
    timing_support(record["plan"], record["checks"])
    run(f"proofread --reply {write(root / 'reply.json', record)}")
    assert json.loads(run("resume"))["recommendation_available"]
    run("finalize")


def test_appendix_after_accepted_review(pilot):
    root, run = pilot
    key, answers = prepare(pilot)
    stage(root, run, key, answers)
    run('decision --abstain --confidence low --reason "Limited scope"')
    (root / "appendix.md").write_text("The original timing applies only to warmup.")
    inv = write(root / "inventory.json", dict(sources={"A": "appendix.md"}, absence={}))
    run(f"inventory --record {inv}")
    assert not json.loads(run("resume"))["export_allowed"]
    run('outline --section summary --content "Warmup timing study"')
    run(
        'verify S1 C1 --line 2 --quote "Baseline 100 ms" --challenge scope --rationale warmup --verdict supported'
    )
    run(f"reserve --budget 0 --output {root}/new.json")
    packet = json.loads((root / "new.json").read_text())
    key = packet["key"]
    answers = {
        k: dict(status="supported", finding="Only warmup", spans=[])
        for k in packet["tasks"]
    }
    stage(root, run, key, answers, "Assess every supplement")
    src = packet["tasks"]["S1/C1"]["source_versions"]["A"]
    item = dict(
        digest=src["digest"],
        outcome="changes",
        reason="Restrict to warmup",
        line=1,
        quote="absent",
    )
    answers["S1/C1"]["supplements"] = {"A": item}
    stage(root, run, key, answers, "exact supplement")
    item["quote"] = "only to warmup"
    stage(root, run, key, answers, "changed supplement")
    item["resolution"] = "The revised summary limits the timing comparison to warmup."
    stage(root, run, key, answers)
    run(
        'decision --abstain --confidence low --reason "Warmup cannot establish steady state"'
    )
    record = proof(root, run)
    timing_support(record["plan"], record["checks"])
    run(f"proofread --reply {write(root / 'reply.json', record)}")
    run("finalize")
    assert "Warmup cannot establish" in next(root.glob("review.r*.md")).read_text()
    task = discovery.plan(cli.load_log(root), root, 0)["tasks"]["supplement/A/1"]
    assert task["lines"][0].endswith("warmup.")


def test_unrelated_exclusion_preserves_check(pilot):
    root, run = pilot
    key, answers = prepare(pilot)
    stage(root, run, key, answers)
    original = cli.load_log(root).audit["host_review"]["hashes"]["S1/C1"]
    from hashlib import sha256

    data = b"Typesetting details"
    (root / "extra.md").write_bytes(data)
    inv = dict(
        sources={"A": "extra.md"},
        absence={},
        exclusions={
            "S1": {
                "A": dict(digest=sha256(data).hexdigest(), reason="No timing results")
            }
        },
    )
    run(f"inventory --record {write(root / 'inventory.json', inv)}")
    assert "S1/C1" in cli.load_log(root).audit["checks"]
    assert json.loads(run("host_plan --budget 0"))["hashes"]["S1/C1"] == original


def test_lost_ack_replay(pilot):
    root, run = pilot
    cmd = 'add_note --text "Timing" --section Results --mutation-id once --expected-revision 0'
    run(cmd)
    run('add_note --text "Other" --section Methods')
    assert json.loads(run(cmd))["committed_revision"] == 1
    run(cmd.replace("Timing", "Conflict"), "Conflicting operation")
    assert cli.load_log(root)._session[1] == 2


def test_upgrade_branch(pilot, tmp_path):
    root, run = pilot
    run('add_note --text "Timing" --section Results')
    with store.connection(root, True) as db:
        db.execute("DROP TABLE operations")
        db.execute("UPDATE session SET version=1")
    run("resume", "Incompatible")
    new = tmp_path / "upgraded"
    run(f"upgrade --destination {new}")
    current = cli.load_log(new)
    assert current.get_note("N1").text == "Timing"
    assert current._session[0] != store.load(root, version=1)._session[0]
    run("resume", "Incompatible")
    run(f"upgrade --destination {new}", "new sibling")


def test_packet_release_crash(pilot):
    root, run = pilot
    with patch("os.replace", side_effect=OSError("before visibility")):
        with pytest.raises(SystemExit):
            prepare(pilot)
    assert not (root / "task.json").exists()
    state = json.loads(run("resume"))
    (attempt,) = state["released_packets"]
    assert not state["unwritten"]
    run(f"reserve --reissue {attempt} --output {root}/again.json", "Only an unwritten")
    run(f"handoff unknown {attempt}")
    receipt = dict(
        attempt=attempt,
        packet_digest=state["released_packets"][attempt]["digest"],
        units=7,
    )
    path = write(root / "usage.json", receipt)
    assert "usage recorded" in run(f"handoff receipt {attempt} --reply {path}")
    assert "duplicate" in run(f"handoff receipt {attempt} --reply {path}")
    assert not cli.load_log(root)._queue[attempt]["answers"]


def test_scoring_assignments():
    key = {
        name: dict(
            venue="V",
            field="F",
            family=name,
            position="main",
            defects=["a", "b"],
            strengths=[],
        )
        for name in ("a", "b")
    }
    row = dict(
        case="a",
        arm="baseline",
        interruption="none",
        client="fixture",
        effort="matched",
        assignment="1",
        repeat=0,
    )
    roster = [
        row,
        dict(row, case="b", assignment="2"),
        dict(row, assignment="3", repeat=1),
    ]
    obs = dict(
        row,
        found=["a", "b"],
        verified=["a", "b"],
        before_pause=[],
        recovered=[],
        credited=[],
        false_major=1,
        major_findings={"m": "verified", "n": "false"},
        seconds=1,
        unauthorized_reads=0,
        stale_reports=0,
        completed=False,
        abstained=False,
    )
    (result,) = score(key, [obs], roster)
    assert result["missing"] == 2 and result["precision"] is result["recall"] is None
    (result,) = score(key, [dict(obs, completed=True)], roster)
    assert result["precision"] == 0.5 and result["recall"] == 1 / 3
    assert result["completed_recall"] == 1
    with pytest.raises(ValueError):
        score(key, [obs, obs], roster)


def test_trace_index():
    index = screening.trace_index(
        ["Fig. 2 shows higher gains for Q_k [7]", "Figure 2 instead uses O_{k}"]
    )
    assert index == dict(
        symbols={"Q_k": [1], "O_k": [2]},
        figures_and_tables={"fig2": [1, 2]},
        comparisons=[1],
        citations=[1],
    )


def test_preregistered_pairs_and_checkpoint_identity():
    from benchmarks.review_skill.validation.continuity import paired

    key = {
        k: dict(
            family=k, field="ml", position="end", venue="V", defects=["D"], strengths=[]
        )
        for k in ("p", "q")
    }
    roster = [
        dict(
            assignment=case + arm,
            case=case,
            arm=arm,
            repeat=0,
            interruption="after",
            client="fixture",
            effort="matched",
        )
        for arm in ("baseline", "reopen")
        for case in key
    ]
    checkpoint = {"D": {"claim": "C1", "version": "v1"}}
    rows = []
    for row in roster:
        recovered = row["arm"] == "reopen"
        ids = ["D"] if recovered else []
        rows.append(
            dict(
                row,
                found=ids,
                verified=ids,
                before_pause=["D"],
                recovered=ids,
                credited=[],
                pause_checkpoint=checkpoint,
                resume_checkpoint=checkpoint if recovered else {},
                seconds=1,
                unauthorized_reads=0,
                stale_reports=0,
                completed=True,
                abstained=False,
                major_findings={},
                false_major=0,
            )
        )
    (comparison,) = paired(key, rows, roster)
    assert comparison["bootstrap_95"] == [1, 1]
    assert comparison["eligible_pairs"] == comparison["scheduled_pairs"] == 2
    rows[-1]["resume_checkpoint"] = {"D": {"claim": "C1", "version": "v2"}}
    with pytest.raises(ValueError, match="Recovery"):
        score(key, rows, roster)


def test_refuse_undocumented_authority(tmp_path):
    import venue_policy

    with pytest.raises(ValueError, match="authority"):
        venue_policy.declaration(permit(tmp_path, role="assigned", confidential=True))
    with pytest.raises(ValueError, match="revocation"):
        venue_policy.declaration(permit(tmp_path, immediate_revocation=True))


def test_version_rejection_precedes_payload(pilot):
    root, run = pilot
    with store.connection(root, True) as db:
        db.execute("UPDATE session SET version=99,body='invalid'")
    run("resume", "Incompatible session identity")


def test_omitted_or_changed_scope_cannot_clear_required_source(pilot):
    root, run = pilot
    from hashlib import sha256

    data = b"Only warmup"
    (root / "a.md").write_bytes(data)
    record = dict(
        sources={"A": "a.md"},
        absence={
            "S1": dict(
                sources=["A"],
                terms=["warmup"],
                locations=["Results"],
                expected=["ablation"],
            )
        },
        exclusions={
            "S1": {"A": dict(digest=sha256(data).hexdigest(), reason="unrelated")}
        },
    )
    with pytest.raises(ValueError, match="nonessential"):
        review_scope.checked(root, record)


def test_packet_failure_before_release_can_retry(pilot):
    root, run = pilot
    commit = store.commit

    def stop(root, log, **kwargs):
        if any(r["state"] == "reserved" for r in log._queue.values()):
            raise OSError("interrupted before release")
        return commit(root, log, **kwargs)

    with patch.object(store, "commit", stop), pytest.raises(SystemExit):
        prepare(pilot)
    assert not (root / "task.json").exists()
    (attempt,) = json.loads(run("resume"))["unwritten"]
    run(f"reserve --reissue {attempt} --output {root}/retry.json")
    assert json.loads((root / "retry.json").read_text())["key"]["attempt"] == attempt


def test_consecutive_reopens_invalidate_both_answers(pilot):
    root, run = pilot
    key, rows = prepare(pilot)
    ids = list(rows)
    first, second, third = [name for name in ids if name != "synthesis"][:3]
    stage(root, run, key, {name: rows[name] for name in (first, second, third)})
    run(f"reopen --question {first}")
    run(f"reopen --question {second}")
    run(f"reserve --budget 0 --output {root}/next.json")
    requested = json.loads((root / "next.json").read_text())["tasks"]
    assert first in requested and second in requested and third not in requested
