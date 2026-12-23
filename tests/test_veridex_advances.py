import json
import pytest
from test_review_skill import session, outline, verify, cli
import science
import triage


def test_enhanced_profile(session):
    root,run = session
    outline(run)
    verify(run)
    run("profile --domain ml --adaptive")
    plan = json.loads(run("host_plan"))
    assert "domain/ml/C1" in plan["tasks"] and "extract/1" in plan["tasks"]
    answers = {key:dict(status="supported",finding="Checked source") for key in plan["tasks"]}
    record = root/"answers.json"
    def submit(error=None):
        record.write_text(json.dumps(dict(plan=plan["plan"],host="fixture",budget=12,answers=answers)))
        run(f"host_review --answers {record}",error)
    submit("list of claim spans")
    answers["extract/1"]["spans"] = [dict(line=2,quote="invented")]
    submit("Unmatched")
    answers["extract/1"]["spans"] = [dict(line=2,quote="Baseline 100 ms",disposition="evidence",reason="Baseline operand for C1")]
    submit()
    run("profile --domain clinical")
    assert "Stale host review" in run("audit")


def test_disagreement(session):
    root,run = session
    outline(run)
    verify(run)
    packet = json.loads(run("ballot W1"))
    assert set(packet)=={"item","source","assertion"}
    votes = [dict(item=packet["item"],reviewer="A",reason="Matched conditions",line=2,
                  quote="Baseline 100 ms",verdict=v) for v in ("sustain","withdraw")]
    path = root/"votes.json"
    def submit(error=None):
        path.write_text(json.dumps(votes))
        run(f"adjudicate W1 --record {path}",error)
    submit("distinct reviewers")
    votes[1]["reviewer"]="B"
    votes[1]["quote"]="fabricated"
    submit("Quote does not match")
    votes[1]["quote"]="proposed 80 ms"
    submit()
    submit("Already adjudicated")
    run("export","Expert dispute")


def test_graph_and_references(session,tmp_path):
    root,run = session
    paper=tmp_path/"source.md"
    paper.write_text("Temperature may affect cell survival.\nz = 2.00, p = 0.90")
    run(f"init {paper} --force --contracts")
    run('add_claim --text "Cell survival responds to exposure" --section Results --claim_type empirical')
    screen=json.loads(run("screen"))
    assert screen["priority"] and screen["normal_pairs"][0]["line"]==2
    assert screen["candidates"][0]["reference"] is None
    assert json.loads(run("screen --reference"))["candidates"][0]["reference"]["claims"]==53
    path=root/"z.json"
    path.write_text(json.dumps(dict(id="test",kind="inference",model="two-sided-normal",
                                   adjusted=False,line=2,quote="z = 2.00, p = 0.90")))
    assert "conflict" in run(f"science C1 --record {path}")
    assert json.loads(run("graph"))["tensions"]==["C1"]
    assert "domain/biology/C1" in json.loads(run("host_plan"))["tasks"]


@pytest.mark.parametrize("quote",["z=1.96, p=.050","z=3, p<.05","one-sided z=2, p=.08",
                                 "z=3, p=.01 and z=4, p=.002","adjusted z=2, p=.9"])
def test_abstentions(quote):
    assert science.inference(dict(model="two-sided-normal",adjusted=False),quote)[0]=="unresolved"


def test_competing_evidence():
    assert not triage.counters("No code",["No code was released."])
    assert triage.counters("No code",["See github.com/example."])[0]["line"]==1
    assert not triage.counters("No code",["References","See github.com/example."])
