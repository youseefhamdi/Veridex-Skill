"""Grounded shortlist controls. No model download required."""
import json
import pytest
from test_review_skill import session,outline
from grounding import signals,packet,allocate
from semantic import evaluate,Index


def test_context_and_caution():
    ev=dict(quote="Matched cohort response increased to 25%.",shared=3,coverage=.8)
    assert set(signals("Matched cohort response decreased to 35%.",ev))=={
        "opposing direction","different value in %"}
    assert not signals("Matched cohort response did not decrease to 25%.",ev)
    assert not signals("Matched cohort response decreased to 35%.",dict(ev,shared=1))
    assert not signals("Matched cohort response increased to 25.0%.",ev)
    assert not signals("Exposure averaged 25 mg.",ev)


def test_later_premise_and_individual_passages():
    index=Index(["The training study was preregistered.",
                 "The matched evaluation includes validation curves and uncertainty estimates."])
    row=packet(index,"A","P","The training study was preregistered. The evaluation does not include validation curves.")
    assert len(row["packet"])==2
    for item in row["packet"]:
        for e in item["evidence"]:
            e.update(contradiction=.9 if "does not" in item["premise"] else .02,entailment=.01)
    result=allocate([row],1,True)[0]
    assert "does not" in result["premise"]
    assert result["evidence"][0]["line"]==2
    assert result["reviewed_clauses"]==2


def test_recover_unfilled_slots():
    papers=[dict(paper="a",lines=[],comments={"u":"No findings","v":"No figures"}),
            dict(paper="b",lines=["Treatment efficacy was evaluated for both cohorts."],
                 comments={"w":"The authors omit treatment efficacy.","x":"The treatment improved efficacy."})]
    out=evaluate(papers,2,strategy="grounded")
    assert {r["uid"] for r in out["selected"]}=={"w","x"}
    assert out["unmatched"]==2 and out["deferred"]==2
    assert out==evaluate(reversed(papers),2,strategy="grounded")
    assert not evaluate(papers,0,strategy="grounded")["selected"]
    with pytest.raises(ValueError,match="strategy"):
        evaluate(papers,1,strategy="unknown")


def test_cli_preserves_original_review(session):
    root,run=session
    outline(run)
    old=(root/"review_log.json").read_bytes()
    assert json.loads(run("semantic"))["strategy"]=="balanced"
    response=json.loads(run("semantic --strategy grounded"))
    assert response["strategy"]=="grounded" and response["selected"][0]["uid"]=="W1"
    assert (root/"review_log.json").read_bytes()==old


def test_paired_is_global_and_requires_single_passage(monkeypatch):
    docs=[dict(paper="x",lines=["Small trial with no controls."],comments={"1":"A small trial.","2":"The trial has controls."})]
    with pytest.raises(ValueError,match="local NLI"):
        evaluate(docs,1,strategy="paired")
    with pytest.raises(ValueError,match="one supplied"):
        evaluate([dict(docs[0],lines=["a","b"])],1,model_dir="test",strategy="paired")
    def stub(rows,*args,**kwargs):
        assert kwargs["max_length"]==512
        for r in rows:
            r["max_contradiction"]=.97 if r["uid"]=="2" else .01
    monkeypatch.setattr("semantic.infer",stub)
    result=evaluate(docs,1,"test",strategy="paired")
    assert result["selected"][0]["uid"]=="2"
    assert "nli_score" not in result["selected"][0]
