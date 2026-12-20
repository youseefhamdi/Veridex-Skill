import json
import pytest
from test_session_store import pilot, permit
from test_review_skill import cli, session, outline, verify
from test_review_queue import verify_pilot_timing, prepare
import review_scope
import research_checks
import stat_verify


def test_new_appendix(pilot):
    root, run = pilot
    outline(run)
    verify_pilot_timing(root, run)
    path = root / "inventory.json"
    data = dict(
        sources={"A": None},
        absence={
            "W1": dict(
                locations=["results"],
                terms=["timing"],
                expected=["ablation"],
                sources=["paper", "A"],
            )
        },
    )
    path.write_text(json.dumps(data))
    run(f"inventory --record {path}")
    assert list(cli.load_log(root).audit["checks"]) == ["S1/N1"]
    verify_pilot_timing(root, run)
    data["sources"]["A"] = "appendix.md"
    supplement = root / "appendix.md"
    supplement.write_text("Results for the ablation.")
    path.write_text(json.dumps(data))
    run(f"inventory --record {path}")
    log = cli.load_log(root)
    assert "decision" not in log.audit and "S1/N1" in log.audit["checks"]
    assert log.audit["reopened"] == ["W1"] and "W1/C1" not in log.audit["checks"]
    supplement.write_text("Changed")
    with pytest.raises(ValueError, match="changed"):
        review_scope.tasks(log, root)


def test_visual_and_replication():
    bounds = research_checks.reduction_bounds((99, 101), (79, 81))
    assert [round(float(x), 2) for x in bounds] == [18.18, 21.78]
    assert bounds[0] < 20 < bounds[1] < 32
    assert (
        stat_verify.replication_scope(
            dict(measured_unit="timer", inference_unit="training run")
        )
        == "different units"
    )


def test_unscored(session, tmp_path):
    root, run = session
    root.rename(tmp_path / "legacy")
    grant = permit(tmp_path, scale="unscored", venue="NDSS")
    run(f"init {tmp_path}/source.md --contracts --pilot --permit {grant}")
    run("outline --section overall_score --content 4", "No verified score")
    run("decision --reason test --confidence low", "Missing scale")


def test_public_specialist(session, tmp_path):
    root, run = session
    root.rename(tmp_path / "legacy")
    grant = permit(
        tmp_path,
        actions=["review", "delegate"],
        capabilities=["cloud", "protected-local", "fresh-context"],
    )
    run(
        f"init {tmp_path}/source.md --contracts --conference icml --pilot --permit {grant}"
    )
    key, _ = prepare(session)
    run(f"handoff cancel {key['attempt']}")
    run(
        f"reserve --budget 0 --role specialist --question S1/C1 --output {root}/specific.json"
    )
    task = json.loads((root / "specific.json").read_text())
    assert list(task["tasks"]) == ["S1/C1"]
    record = dict(
        key=task["key"],
        answers={
            "S1/C1": dict(
                status="supported",
                finding="Baseline is reported",
                evidence=[dict(line=2, quote="Baseline 100 ms")],
            )
        },
    )
    path = root / "specialist.json"
    path.write_text(json.dumps(record))
    run(f"handoff stage {task['key']['attempt']} --reply {path}")
    assert (
        "specialists"
        in json.loads(run("host_plan --budget 0"))["tasks"]["synthesis"]["input"]
    )
    assert not cli.load_log(root).audit.get("host_review")


def test_trial_denominators():
    from benchmarks.review_skill.validation.continuity import score

    key = {
        "case": dict(
            family="f",
            field="systems",
            venue="fixture",
            position="middle",
            defects=["A", "B"],
            strengths=["S"],
        )
    }
    run = dict(
        case="case",
        arm="reopen",
        interruption="before",
        client="codex",
        effort="matched",
        found=["A"],
        verified=["A"],
        before_pause=[],
        recovered=[],
        credited=["S"],
        false_major=0,
        completed=True,
        abstained=True,
        seconds=10,
        unauthorized_reads=0,
        stale_reports=0,
    )
    row = score(key, [run])[0]
    assert row["recall"] == row["discovery"] == 0.5 and row["recovery"] is None
    after = score(
        key, [dict(run, interruption="after", before_pause=["A"], recovered=["A"])]
    )[0]
    assert after["discovery"] is None and after["recovery"] == 1
    with pytest.raises(ValueError):
        score(key, [run, run])


def test_source_dependence_and_distinct_panel_findings():
    from result_graph import panel_claims
    from evidence_paths import source_uses

    rows = {
        key: dict(
            files={"raw.csv": "same"},
            record=dict(
                figures=[dict(page=3, label="Figure 1", panel="A", support=judgment)]
            ),
        )
        for key, judgment in [("C1", "direct"), ("C2", "contradiction")]
    }
    assert panel_claims(rows)[0]["claims"] == {"C1": "direct", "C2": "contradiction"}
    assert len(source_uses(rows)[0]["uses"]) == 2
