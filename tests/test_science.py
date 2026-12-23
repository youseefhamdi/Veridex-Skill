"""Scientific gates and blinded evaluation regression tests."""
import json
from pathlib import Path
import pytest
from test_review_skill import session, cli, outline, verify


def submit(tmp_path, run, record, error=None):
    path = tmp_path / "check.json"
    path.write_text(json.dumps(record))
    return run(f"science C1 --record {path}", error)


def test_multiple_checks_and_change(session, tmp_path):
    root, run = session
    outline(run)
    verify(run)
    rec = dict(id="speed", kind="comparison", line=2, quote="Baseline 100 ms, proposed 80 ms.",
               metric="latency", unit="ms", split="test", cohort="all", run="A", operation="ratio",
               values=["100","80"], expected="1.25", tolerance="0")
    assert "consistent" in submit(tmp_path, run, rec)
    assert "Verify W1/C1" in run("audit")
    submit(tmp_path, run, dict(rec, id="change", values=["80","100"], operation="percent", expected="-20"))
    assert len(cli.load_log(root).audit["science"]["C1"]) == 2
    submit(tmp_path, run, dict(rec, values=["101","80"]), "operand")
    submit(tmp_path, run, dict(rec, values=["100","8"]), "operand")
    submit(tmp_path, run, dict(rec, quote="100 seconds"), "Quote does not match")
    submit(tmp_path, run, dict(rec, tolerance="-1"), "tolerance")
    submit(tmp_path, run, dict(rec, expected="NaN"), "finite")
    verify(run)
    report = run("finalize")
    assert "speed" in report and "change" in report and "1.25" in report


def test_proof_gate(session, tmp_path):
    root, run = session
    (tmp_path / "proof.md").write_text("For nonnegative x, x/x = 1.")
    run(f"init {tmp_path}/proof.md --force")
    run('add_claim --text "x/x = 1" --claim_type proof --section Lemma')
    run('update_claim --id C1 --status supported --reason algebra')
    rec = dict(id="lemma", kind="identity", line=1, quote="For nonnegative x, x/x = 1.",
               lhs="x/x", rhs="1", domain="nonnegative")
    assert "undefined at x=0" in submit(tmp_path, run, rec)
    assert "Reconcile C1" in run("audit")
    run('update_claim --id C1 --status invalid --reason "Zero is included"')
    assert "Reconcile C1" not in run("audit")
    assert "Audit calculations" not in run("audit")
    submit(tmp_path, run, dict(rec, lhs="x + 1"), "equation")


@pytest.mark.parametrize("lhs,rhs,domain,verdict", [
    ("x/x", "1", "positive", "consistent"),
    ("(x*x-1)/(x-1)", "x+1", "positive", "conflict"),
    ("x*x + 2*x + 1", "(x+1)*(x+1)", "real", "consistent"),
    ("(x+1)/(x+1)", "1", "nonnegative", "consistent"),
    ("x*x", "x", "nonnegative", "conflict"),
    ("x/(x*x+1)", "1", "real", "unresolved"),
])
def test_identity_domain(lhs, rhs, domain, verdict):
    from science import identity
    assert identity(lhs, rhs, domain)[0] == verdict


@pytest.mark.parametrize("text", ["__import__('os')", "x**999999999", "[x]", "1.0", "other", "x"*500])
def test_proof_language_closed(text):
    from science import identity
    with pytest.raises(ValueError):
        identity(text, "1", "real")


def test_paired_reproduction(session, tmp_path):
    root, run = session
    outline(run)
    results = tmp_path / "runs.csv"
    results.write_text("seed,baseline,proposed\n1,100,80\n2,90,70\n3,95,95\n")
    (tmp_path / "config.json").write_text('{"metric":"latency"}')
    (tmp_path / "split.json").write_text('{"train":["a"],"test":["b"]}')
    rec = dict(id="runs", kind="paired", line=2, quote="Baseline 100 ms, proposed 80 ms.",
               metric="latency", unit="ms", split="test", cohort="all", run="A",
               results="runs.csv", config="config.json", partitions="split.json",
               commit="c"*40, expected="-13.333", tolerance="0.001", reported_p="0.5", p_tolerance="0")
    assert "consistent" in submit(tmp_path, run, rec)
    assert "p=0.5" in submit(tmp_path, run, rec)
    assert "conflict" in submit(tmp_path, run, dict(rec, reported_p="0.01"))
    results.write_text("seed,baseline,proposed\n1,100,80\n1,100,80\n")
    assert "changed or missing" in run("audit")
    submit(tmp_path, run, rec, "duplicate")
    results.write_text("seed,baseline,proposed\n1,100,80\n2,90,70\n")
    (tmp_path / "split.json").write_text('{"train":["b"],"test":["b"]}')
    assert "overlap" in submit(tmp_path, run, rec)
    (tmp_path / "config.json").unlink()
    run("finalize", "changed or missing")


def test_numeric_boundaries():
    from science import comparison
    rec = dict(quote="The score rose from 8 to 10.", values=["8","10"],
               operation="difference", expected="-2", tolerance="0")
    with pytest.raises(ValueError, match="order"):
        comparison(rec)
    with pytest.raises(ValueError, match="operand"):
        comparison(dict(rec, quote="The score rose from 8 to 10,000."))
    with pytest.raises(ValueError, match="operand"):
        comparison(dict(rec, quote="The score rose from 1,008 to 10."))


def test_identity_substring_not_accepted(tmp_path, session):
    _, run = session
    path = tmp_path / "eq.md"
    path.write_text("x/x = 10.")
    run(f"init {path} --force")
    run('add_claim --text "x/x" --section Results --claim_type proof')
    rec = dict(kind="identity",id="wrong",line=1,quote="x/x = 10.",lhs="x/x",rhs="1",domain="positive")
    submit(tmp_path,run,rec,"equation")


@pytest.mark.parametrize("assertion,expected", [
    ("The signed change was −3.", None), ("The signed change was +3.", "signed change"),
    ("The signed change was -3.0 percentage points.", None),
    ("The signed change was −3.26%.", None),
    ("The signed change was −3.00%.", "signed change"),
    ("The signed change was 0.", "signed change"),
])
def test_signed_changes(assertion, expected):
    from research_checks import check_assertions
    if expected:
        with pytest.raises(ValueError, match=expected):
            check_assertions(assertion, "Accuracy fell from 92% to 89%.", {})
    else:
        check_assertions(assertion, "Accuracy fell from 92% to 89%.", {})


def test_all_ties_and_paired_conflicts(tmp_path):
    from science import paired
    rec = dict(metric="latency", unit="ms", split="test", cohort="all", run="A",
               results="runs.csv", config="config.json", partitions="split.json",
               commit="c"*40, expected="0", tolerance="0", reported_p="1", p_tolerance="0")
    (tmp_path / "config.json").write_text('{"metric":"latency"}')
    (tmp_path / "split.json").write_text('{"train":["a"],"test":["b"]}')
    (tmp_path / "runs.csv").write_text("seed,baseline,proposed\n1,5,5\n2,6,6\n")
    assert paired(rec, tmp_path, {})[0] == "unresolved"
    with pytest.raises(ValueError, match="Configuration mismatch"):
        paired(dict(rec,metric="accuracy"), tmp_path, {})
    (tmp_path / "runs.csv").write_text("seed,baseline,proposed\n1,5,6\n2,6,7\n3,4,5\n4,1,2\n5,1,2\n6,2,3\n")
    assert paired(dict(rec,expected="1",reported_p="0.03125"), tmp_path, {})[0] == "consistent"


def test_usage_ledger_tracks_failures_and_cached_calls(session):
    from unittest.mock import Mock
    from types import SimpleNamespace
    from second_pass import inspect
    root, run = session
    outline(run)
    verify(run)
    client = Mock()
    log = cli.load_log(root)
    save = lambda: cli.save_log(log, root)
    create = client.chat.completions.create
    msg = SimpleNamespace(content='{"status":"supported","finding":"unit checked"}')
    response = SimpleNamespace(model="fixture", usage=SimpleNamespace(prompt_tokens=103,completion_tokens=5),
                               choices=[SimpleNamespace(finish_reason="stop",message=msg)])
    create.side_effect = [response, RuntimeError("private failure message"), response]
    with pytest.raises(RuntimeError):
        inspect(log,root,client,save)
    inspect(log,root,client,save)
    run('decision --confidence medium --reason "Ready"')
    log = cli.load_log(root)
    inspect(log,root,client,save)
    assert "Ready for export" in run("audit")
    stats = json.loads(run("verification_usage"))
    assert (stats["attempts"],stats["failed"],stats["cache_hits"]) == (3,1,3)
    assert stats["input_tokens"] == 206 and stats["output_tokens"] == 10
    assert stats["unknown_usage"] == 1
    assert "private" not in (root/"verification_usage.jsonl").read_text()


def test_disjoint_operands(session, tmp_path):
    root, run = session
    outline(run)
    rec = dict(id="cells", kind="comparison", metric="latency", unit="ms", split="test",
               cohort="all", run="table", operation="ratio", values=["100","80"],
               expected="1.25", tolerance="0",
               operands=[dict(line=2,quote="Baseline 100 ms"),dict(line=2,quote="proposed 80 ms")])
    assert "consistent" in submit(tmp_path, run, rec)
    submit(tmp_path, run, dict(rec, values=["80","100"]), "operand")
    submit(tmp_path, run, dict(rec, operands=[rec["operands"][0]]*2), "operand")
    submit(tmp_path, run, dict(rec, operands=[dict(line=1,quote="Baseline 100 ms"),rec["operands"][1]]), "Quote does not match")
    verify(run)
    report = run("finalize")
    assert "Operand 1" in report and "Operand 2" in report
