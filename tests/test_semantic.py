import json
import pytest
from test_review_skill import session, outline, verify
from semantic import Index, balanced, evaluate, infer, rank, rerank


def test_references_and_scope():
    lines=["We use two comparators.","References","Runtime comparisons in other studies.",
           "Appendix B","Runtime comparisons used the held-out cohort."]
    item=Index(lines).check("The authors do not report runtime comparisons.")[0]
    assert item["kind"]=="absence"
    assert item["evidence"][0]["line"]==5
    for row in item["evidence"]:
        assert row["line"]!=3 and row["quote"] in lines[row["line"]-1]
    assert rerank(item,[[.95,.03,.02]])>item["score"]>rerank(item,[[.01,.98,.01]])


def test_semantic_session(session):
    root,run=session
    outline(run)
    verify(run)
    run("profile --domain auto")
    old=(root/"review_log.json").read_bytes()
    assert json.loads(run("semantic --limit 0"))["deferred"]==1
    plan=json.loads(run("host_plan"))
    assert plan["tasks"]["W1/C1"]["premises"][0]["evidence"]
    assert old==(root/"review_log.json").read_bytes()
    run("semantic --limit -1","nonnegative")


def test_batch_budget_and_provenance():
    docs=[dict(paper=str(k),lines=["The appendix gives training curves and validation curves."],
               comments={f"{k}-{j}":"The authors do not show training curves." for j in range(n)})
          for k,n in enumerate([3,9])]
    result=evaluate(docs,4)
    assert sum(x["paper"]=="0" for x in result["selected"])==1
    assert result["deferred"]==8
    assert evaluate(reversed(docs),4)==result
    assert not evaluate([],3)["selected"]
    assert not evaluate([dict(paper="B",lines=[],comments={"c":"Not mentioned."})],10)["selected"]
    with pytest.raises(ValueError,match="one document"):
        evaluate(docs+docs,4)
    with pytest.raises(ValueError,match="unique"):
        evaluate([docs[0],dict(docs[0],paper="Z")],4)


def test_missing_model(tmp_path):
    with pytest.raises(ValueError,match="local DeBERTa"):
        infer([],tmp_path)
