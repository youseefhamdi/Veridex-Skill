from copy import deepcopy
import pytest
from benchmarks.review_skill.validation import whole_paper as wp


def votes(**labels):
    return [
        dict(
            expert=reader,
            reason="Checked against primary sources",
            judgment=deepcopy(labels),
        )
        for reader in ("A", "B")
    ]


def study():
    config = dict(
        client="codex",
        model="model-v1",
        effort="medium",
        version="1",
        archive="1" * 64,
        prompt="2" * 64,
    )
    case = dict(
        family="fam1",
        field="systems",
        venue="TIFS",
        source="0" * 64,
        ballots=votes(decision="major", defects=["D"], strengths=["S"]),
    )
    clean = dict(
        case,
        family="fam2",
        source="3" * 64,
        ballots=votes(decision="accept", defects=[], strengths=["S"]),
    )
    lock = wp.freeze(
        dict(
            identity_checked=True,
            blinded=True,
            repeats=2,
            arms=dict(A=config, B=dict(config, client="opencode")),
            cases=dict(paper=case, clean=clean),
        )
    )
    runs = {}
    for uid, slot in lock["assignments"].items():
        clean = slot["case"] == "clean"
        runs[uid] = dict(
            source=lock["protocol"]["cases"][slot["case"]]["source"],
            config=lock["protocol"]["arms"][slot["arm"]],
            completed=True,
            decision="major",
            confidence=0.8,
            findings=dict(F="Concern", G="Strength"),
        )
        if slot["repeat"] and not clean:
            runs[uid].update(
                completed=False, decision="failed", confidence=None, findings={}
            )
    ratings = {}
    for packet in wp.blinded(lock, runs):
        assert set(packet) == {"id", "source", "findings", "digest"}
        if not packet["findings"]:
            continue
        clean = packet["source"] == "3" * 64
        ratings[packet["id"]] = dict(
            digest=packet["digest"],
            votes=votes(
                unsupported=["F"] if clean else [],
                other=[],
                S=["G"],
                **({} if clean else {"D": ["F"]}),
            ),
        )
    return lock, runs, ratings


def test_adjudicated_metrics():
    report = wp.evaluate(*study())
    row = report["groups"][0]
    assert row["recall"] == 0.5 and row["precision"] == 1 / 3
    assert row["false_per_clean"] == 1 and row["agreement_all"] == 0.25
    assert row["brier"] == pytest.approx((0.04 + 0.64 + 0.64) / 3)
    assert row["family_bootstrap_95"]["agreement_all"]["valid"] == 2000
    assert len(report["stability"]) == 3 and not report["release_authorized"]


def test_missing_and_changed():
    lock, runs, ratings = study()
    uid = next(iter(ratings))
    runs[uid]["findings"]["F"] = "Different"
    with pytest.raises(ValueError, match="Changed findings"):
        wp.evaluate(lock, runs, ratings)
    del runs[uid]
    with pytest.raises(ValueError, match="Missing or unexpected"):
        wp.blinded(lock, runs)


def test_conflict_requires_independent_ruling():
    rows = votes(D=["F"])
    rows[1]["judgment"]["D"] = []
    with pytest.raises(ValueError, match="third"):
        wp.adjudicate(rows, ["D"])
    rows.append(dict(rows[0], expert="a"))
    with pytest.raises(ValueError, match="distinct"):
        wp.adjudicate(rows, ["D"])
    rows[-1]["expert"] = "C"
    assert wp.adjudicate(rows, ["D"]) == {"D": ["F"]}


def test_duplicate_in_nonfinal_ballot():
    lock, runs, ratings = study()
    ballot = next(iter(ratings.values()))
    ballot["votes"].append(dict(ballot["votes"][1], expert="C"))
    ballot["votes"][0]["judgment"]["other"].append("F")
    with pytest.raises(ValueError, match="Classify every finding once"):
        wp.evaluate(lock, runs, ratings)


def test_cli_freeze_blind_score(tmp_path, monkeypatch, capsys):
    import json, sys

    lock, runs, ratings = study()

    def save(filename, obj):
        path = tmp_path / filename
        path.write_text(json.dumps(obj))
        return str(path)

    def execute(action, source, target, *flags):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "whole_paper.py",
                action,
                source,
                "--output",
                str(tmp_path / target),
                *flags,
            ],
        )
        wp.main()
        return capsys.readouterr().out.strip()

    digest = execute("freeze", save("p.json", lock["protocol"]), "frozen.json")
    assert digest == wp.canonical(json.loads((tmp_path / "frozen.json").read_text()))
    source = save("lock.json", lock)
    flags = ["--digest", wp.canonical(lock), "--runs", save("runs.json", runs)]
    record = execute("blind", source, "packets.json", *flags)
    assert record.split()[1] == wp.canonical(runs)
    flags.extend(
        [
            "--ratings",
            save("ratings.json", ratings),
            "--runs-digest",
            wp.canonical(runs),
        ]
    )
    execute("score", source, "scores.json", *flags)
    assert not json.loads((tmp_path / "scores.json").read_text())["release_authorized"]
    next(iter(runs.values()))["confidence"] = 0.1
    save("runs.json", runs)
    with pytest.raises(ValueError, match="Run record changed"):
        execute("score", source, "new.json", *flags)


def test_unresolved_objections_do_not_inflate_precision():
    lock, runs, ratings = study()
    for ballot in ratings.values():
        for vote in ballot["votes"]:
            j = vote["judgment"]
            j["unresolved"] = j["unsupported"]
            j["unsupported"] = []
    row = wp.evaluate(lock, runs, ratings)["groups"][0]
    assert row["unresolved_major"] == 2
    assert row["precision"] is None and row["adjudicated_precision"] == 1


def test_failed_clean_control_has_no_false_alarm_rate():
    row = wp.summarize([dict(family="control", completed=False, n=0, hits=set(),
                             fp=0, confidence=None, decision="failed", correct=0,
                             credited=0, strengths=1)])
    assert row["clean_assigned"] == 1 and row["false_per_clean"] is None
