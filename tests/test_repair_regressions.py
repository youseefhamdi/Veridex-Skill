"""Integration checks against small synthetic papers, without network calls."""
import json
from unittest.mock import patch

import pytest

from test_review_skill import cli, session
from test_session_store import pilot
from test_review_queue import prepare
import arithmetic
import contracts
import propositions
import reconciliation
import research_checks
import review_scope
import session_policy
import session_store
import stat_verify
from paired_review import adjust


def test_proof_revision_exact(pilot):
    root, run = pilot
    log = cli.load_log(root)
    log.audit["decision"] = {"reason": "fixture"}
    import audit
    with patch.object(review_scope, "statements", return_value=["test"]):
        log.audit["proofread"] = dict(dependencies={"a": 1}, draft_digest="fixture",
            publication_revision=log._session[1], binding=audit.fingerprint(log.audit["decision"]),
            sentences=audit.fingerprint(["test"]))
        assert review_scope.verified(log)
        session_store.commit(root, log)
        assert not review_scope.verified(log)


def test_cancelled_usage(pilot):
    root, run = pilot
    key, _ = prepare(pilot)
    run(f"handoff cancel {key['attempt']}")
    assert key["attempt"] in json.loads(run("resume"))["usage_pending"]


@pytest.mark.parametrize("filename", [".snapshot", ".veridex-suspended", "review.sqlite3", "paper.md"])
def test_reserved_session_output(tmp_path, filename):
    with pytest.raises(ValueError, match="Reserved"):
        session_policy.check_file(tmp_path, tmp_path / filename, new=True)


def test_unmarked_legacy_permissions_precede_read(session):
    root, _ = session
    root.chmod(0o755)
    try:
        with patch("builtins.open", side_effect=AssertionError("premature read")):
            with pytest.raises(ValueError, match="owner-only"):
                cli.load_log(root)
    finally:
        root.chmod(0o700)


def test_local_receipt(session, tmp_path):
    root, run = session
    run(f"init {tmp_path}/source.md --force --confidential")
    run('add_claim --text "Two groups" --section Intro --claim_type citation')
    article = root / "local.txt"
    article.write_text("Two groups.")
    run(f'literature C1 --source-file {article} --query groups --passage "Two groups." '
        '--comparison matched --published 2025-01-02 --as-of 2025-03-01 --relation supports --standing current')
    row = cli.load_log(root).audit["literature"]["C1"][0]
    assert research_checks.eligible(row) and not row["url"]
    row.pop("author_match")
    assert not research_checks.eligible(row)


def test_checked_claims():
    assert not list(arithmetic.problems("1 m × 1 m = 1 m²"))
    assert list(arithmetic.problems("1 m × 1 m = 1 m"))
    assert propositions.negatives("it doesn't have errors") == "it has errors"
    assert propositions.negatives("we didn’t find problems") == "we found problems"
    assert adjust(.8, [{"upper": .8, "probability": .2}]) == .5
    assert "challenge/W1/C1".startswith(contracts.DISPUTABLE)
    assert stat_verify.replication_scope(dict(measured_unit="µm", inference_unit="μm")) == "same declared unit"
    assert stat_verify.checks("Adjusted analysis. 2 of 4 (90%).")[0]["verdict"] == "contradicted"


def test_duplicate_run(tmp_path):
    with pytest.raises(ValueError, match="duplicate"):
        reconciliation.compare(tmp_path, {"record": {"artifacts": [{"run": "r"}] * 2}})


def test_explicit_percent_equations():
    from constraints import grounded
    for expression in ("10% + 20% = 35%", r"10\% + 20\% = 35\%", "20% − 5% = 10%"):
        assert list(arithmetic.problems(expression))
        assert not grounded(expression, [expression])
    assert not list(arithmetic.problems("10% + 20% = 30%"))


def test_bibliography_filter_before_limit():
    from retrieval import Graph
    from semantic import Index
    lines = ["Trial performance shows improvement.", r"\section*{References}",
             "Trial performance improvement improvement improvement.", "Appendix", "Extra observations."]
    assert Graph(lines).find("trial performance improvement", 1) == [1]
    assert all(row["line"] != 3 for row in Index(lines).lookup("trial performance improvement"))


def test_request_replay_with_date_and_external_source(pilot, tmp_path):
    from datetime import date
    from types import SimpleNamespace
    root, _ = pilot
    source = tmp_path / "external.txt"
    source.write_text("source")
    log = cli.load_log(root)
    args = SimpleNamespace(mutation_id="source", expected_revision=log._session[1],
                           source_file=source, published=date(2025, 1, 2))
    with session_store.request(root, args) as replay:
        assert replay is None
        session_store.commit(root, log)
    with session_store.request(root, args) as replay:
        assert replay == log._session[1]
    source.write_text("different source")
    with pytest.raises(ValueError, match="Conflicting"):
        with session_store.request(root, args):
            pytest.fail("Changed source accepted")


def test_current_draft_required_at_readiness(pilot):
    import audit
    from hashlib import sha256
    root, _ = pilot
    log = cli.load_log(root)
    log.audit["decision"] = {"reason": "fixture"}
    with patch.object(review_scope, "statements", return_value=["test"]), \
         patch.object(review_scope, "draft", return_value="first") as render:
        log.audit["proofread"] = dict(dependencies={"a": 1}, evidence=True,
            draft_digest=sha256(b"first").hexdigest(), publication_revision=log._session[1],
            binding=audit.fingerprint(log.audit["decision"]), sentences=audit.fingerprint(["test"]))
        assert review_scope.verified(log, root)
        render.return_value = "changed supplement"
        assert not review_scope.verified(log, root)


def test_nested_points_do_not_survive_withdrawal(session):
    from test_review_skill import outline
    import audit
    root, run = session
    outline(run)
    log = cli.load_log(root)
    tasks = ["clause/W1/3", "challenge/W1/C1", "clause/W10/3"]
    log.audit["question_revisions"] = dict.fromkeys(tasks, 2)
    log.audit["specialists"] = {task: dict(question=task) for task in tasks}
    audit.withdraw(log, "W1")
    assert log.audit["question_revisions"] == {tasks[-1]: 2}
    assert [bool(r.get("superseded")) for r in log.audit["specialists"].values()] == [True, True, False]


def test_scoped_trend_and_author_conflicts():
    for cue in ("No convincing evidence shows that prices ", "We failed to show that prices ",
                "We could not establish that prices "):
        assert not research_checks.affirmative(research_checks.TREND, cue + "rose by 2%")
    for cue in ("No change in sales, but prices ", "It is not unlikely to have "):
        assert research_checks.affirmative(research_checks.TREND, cue + "increased by 2%")
    row = dict(author_match="matched", cited_families=["a"], registry={"families": ["a"]},
               sha256="a"*64, locations=["p1"], standing="current", published="2023", cutoff="2024")
    assert research_checks.eligible(row)
    assert not research_checks.eligible(dict(row, registry={"families": ["b"]}))
    assert not research_checks.eligible(dict(row, metadata_checks={"year": "conflict"}))


@pytest.mark.parametrize("prefix", [
    "There is no evidence that accuracy ", "It is unclear whether accuracy ",
    "Accuracy might have ", "Evidence is inconclusive. Accuracy could plausibly have ",
    "We cannot determine whether accuracy ",
])
def test_uncertain_direction_cannot_substantiate_a_definite_claim(prefix):
    text = prefix + "increased from 70% to 80%."
    assert not research_checks.affirmative(research_checks.TREND, text)
    with pytest.raises(ValueError, match="uncertain"):
        research_checks.check_assertions("Accuracy increased from 70% to 80%.", text, {})


def test_uncertainty_stops_at_contrast_and_month_is_not_modal():
    text = "It is unclear whether sales changed, but in May revenue rose from 70% to 80%."
    assert research_checks.affirmative(research_checks.TREND, text)
    research_checks.check_assertions("Revenue rose from 70% to 80%.", text, {})
