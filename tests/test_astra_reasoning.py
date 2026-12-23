import json
import pytest
from test_review_skill import session, outline
from astra_review import apply, plan, unique
from reasoning import evaluate
from symbolic import derive, relation

@pytest.mark.parametrize("expression,expected",[
    ("12/30*100=40",True),("12/30*100=45",False),("15+15=30",False),
    ("40>30",True),("12/0=30",False),("12**30=40",False),("12.0=12",True),
    ("3<12<40",False),("support unknown",None),("12/30=0.4",True)])
def test_exact(expression,expected):
    assert relation(expression,"Observed 40 or 45 percent (0.4).",["12 of 30."]) is expected

def test_chain():
    lines=["All sparrows are birds.","No birds are mammals.","Nora is a sparrow."]
    assert derive(lines,"Nora is a mammal.")[:2]==("contradicted",[3,1,2])
    assert derive(lines,"All sparrows are mammals.")[0]=="contradicted"
    assert derive(lines[:2],"All sparrows are mammals.") is None
    assert derive(lines,"All birds are sparrows.") is None
    assert derive(lines+["Nora is a mammal."],"Nora is a mammal.")[0]=="insufficient"

def test_binding_and_quotes():
    docs=[dict(paper="p",comments={"q":"Nora is a mammal."},lines=["No birds are mammals.","Nora is a bird."])]
    p=plan(docs)
    a=dict(model=p["model"],effort=p["effort"],plan=p["plan"],answers={"q":dict(label="F",lines=[1,2],reason="Exclusion.")})
    row=apply(evaluate(docs),p,a)["claims"][0]
    assert row["verdict"]=="contradicted"
    assert row["host"]["evidence"][0]["quote"]==docs[0]["lines"][0]
    with pytest.raises(ValueError):
        apply(evaluate(docs),p,dict(a,plan="stale"))
    for invalid in ([0],[3],[True],[1,1]):
        a["answers"]["q"]["lines"]=invalid
        with pytest.raises(ValueError):
            apply(evaluate(docs),p,a)
    with pytest.raises(ValueError):
        json.loads('{"a":1,"a":2}',object_pairs_hook=unique)

def test_cli(session):
    root,run=session
    outline(run)
    prior=(root/"review_log.json").read_bytes()
    p=json.loads(run("reason --astra-plan"))
    assert "answers" not in p
    for name,label in [("first","F"),("second","T")]:
        answers={uid:dict(label=label,lines=[1],reason="Check scope.") for uid in p["tasks"]}
        (root/name).write_text(json.dumps(dict(model=p["model"],effort=p["effort"],plan=p["plan"],answers=answers)))
    r=json.loads(run(f"reason --astra-answers {root}/first --astra-counter {root}/second"))
    assert all(c["suggestion"]=="insufficient" for c in r["claims"])
    assert prior==(root/"review_log.json").read_bytes()

@pytest.mark.parametrize("formula,claim,quotes,expected",[
    ("1<2<3","Position 2",["Values 1 and 3"],True),
    ("1<2>3","Position 2",["Values 1 and 3"],False),
    ("0.9-0.6=0.3","The first was higher",["0.9 and 0.6"],True),
    ("0.9-0.6=0.4","The first was higher",["0.9 and 0.6"],False),
    ("38>50","A majority",["38%"],False),
    ("61>50","A majority",["61%"],True),
    ("61>50","The rate rose",["61%"],False),
    ("20>12","Over a dozen",["20"],True)])
def test_derived_values(formula,claim,quotes,expected):
    assert relation(formula,claim,quotes) is expected
