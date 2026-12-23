"""Release regressions independent of the historical benchmark runner."""
import json
import pytest
from test_review_skill import session, outline, verify
import arithmetic
import allocation

@pytest.mark.parametrize("template,result", [
    ("We retained 12 of 60 records, or {}%.",20),
    ("40 of 100 records represent {}%.",40),
    ("Latency dropped from 60 to 40 ms, saving {} ms.",20),
    ("Latency dropped from 1 s to 300 ms, saving {} ms.",700),
    ("The mean of 12 and 22 is {}.",17),
    ("Going from 25 to 35 represents {}% growth.",40),
    ("The larger sample (45) was {} times the smaller one (15).",3),
    ("Accuracy rose 32% → 44% (+{} percentage points).",12),
    ("Accuracy rose from 32% to 44%, gaining {} percentage points.",12),
    ("We pooled two cohorts (n=14 and n=9) for a total of {}.",23),
    ("14 trials were run at each of 9 sites ({} trials overall).",126),
    ("14 trials at 9 sites produce {} trials.",126),
    ("(15 + 3) / 2 = {}.",9),
    ("3 + 2 * 5 = {}.",13),
    ("(0.2 + 0.3) / 2 = {}.",0.25),
    ("2 * (8 - 3) = {}.",10),
])
def test_pairs(template,result):
    assert not list(arithmetic.problems(template.format(result)))
    assert list(arithmetic.problems(template.format(result+1)))

def test_constraints():
    for s in ["20 / (2 - 2) = 0", "12 > 20", "15 of 10 cases represent 150%.",
              "Latency rose from 100 ms to 80 ms.", "5 + 3 < 8", "0.2 + 0.1 = 0.4"]:
        assert list(arithmetic.problems(s)), s
    for s in ["12 < 20","Latency fell from 100 ms to 80 ms.", "0.2 + 0.1 = 0.3", "p < 0.05",
              "5 + 3 <= 8", "Table 2 shows 12 of 20 cases.", "10 / 20 = 50%"]:
        assert not list(arithmetic.problems(s)), s

@pytest.mark.parametrize("statement,blocked", [
    ("The mean of 100 ms and 80 ms is 90 ms.",False),
    ("The mean of 100 and 80 is 90.",True),
    ("The mean of 100 ms and 80 ms is 91 ms.",True),
    ("The mean of 100 and 80 is 91.",True),
    ("The mean of 10 and 8 is 9.",True),
    ("Latency was 100 s against 80 s.",True),
    ("Latency was 100 ms against 80 ms.",False),
    ("Latency was 100 ms against 100 ms.",True),
    ("Latency was 100 ms against 80 ms, giving 77.",True),
])
def test_scripted_host(session,tmp_path,statement,blocked):
    root,run=session
    run(f"init {tmp_path}/source.md --rigorous --force")
    outline(run)
    verify(run)
    run(f'outline --section summary --content "{statement}"')
    p=json.loads(run("host_plan --budget 0"))
    answers={k:dict(status="supported",finding="OK",sources=["W1/C1","S1/N1"]) for k in p["tasks"]}
    path=tmp_path/"answers.json"
    path.write_text(json.dumps(dict(host="test",budget=0,plan=p["plan"],answers=answers)))
    run(f"host_review --answers {path}")
    run('decision --confidence medium --reason "Tested"')
    for cmd in ["finalize","export --no-evidence"]:
        run(cmd,"Recheck" if blocked else None)
        assert (root/"review.md").exists()!=blocked

def test_risk():
    assert allocation.risk("The mean of 100 and 80 is 90.") > allocation.risk("Discusses timings.")


def test_lazy_init_and_restore(tmp_path):
    import subprocess
    import sys
    from test_review_skill import cli, SKILL
    source=tmp_path/"paper.md"
    source.write_text("Text")
    root=tmp_path/"log"
    subprocess.run([sys.executable,"-S",str(SKILL/"review_cli.py"),"--dir",str(root),
                    "init",str(source),"--conference","icml","--contracts"],check=True)
    log=cli.load_log(root)
    assert log.conference==log.review_outline.conference=="icml" and log.audit["contracts"]
    assert not ((root/"review_log.json").stat().st_mode & 0o077)


def test_numeric_tokens():
    from constraints import grounded
    assert grounded("0.2+0.1=0.3",["0.1 and 0.2"])
    assert not grounded("0.2+0.1=0.3",["0.2"])
    assert not grounded("100 ms against 80 ms",["100 ms and 80e-2 ms"])
    assert grounded("Increased by 50% from 20% to 30%.",["20% and 30%"])


@pytest.mark.parametrize("statement,bad",[
    ("3 + 4 = 2 * 3 + 1", False),
    ("2 * 3 = 6 + 1", True),
    ("x + 2 = 5", False),
    ("y * 4 + 2 = 14", False),
    ("(2 + 3) * 4 = 10 + 11", True),
    ("(2 + 3) * 4 = 10 + 10", False),
    ("1 / 3 = 0.33.", False),
    ("0.25 = 25%.", False),
    ("5 < 2 + 1", True),
    ("1 + 1 = 2 / 0", True),
    ("2*3=6. The result holds.", False),
])
def test_expression_boundaries(statement,bad):
    assert bool(list(arithmetic.problems(statement)))==bad


def test_endpoint_order_and_scope():
    from constraints import grounded
    assert not grounded("Accuracy rose from 20% to 30%.",["Accuracy fell from 30% to 20%."])
    assert grounded("Accuracy rose from 20% to 30%.",["Accuracy increased from 20% to 30%."])
    assert not grounded("Accuracy rose from 20% to 30%.",["Accuracy increased from 20% to 40%. Another run reached 30%."])
