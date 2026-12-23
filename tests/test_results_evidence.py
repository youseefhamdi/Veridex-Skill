from test_review_skill import session
from result_graph import bundle
from premise_search import Search
from astra_review import plan,apply
from reasoning import evaluate
import pytest

HEADER=["Outcome Measurement:","Completion rate","Response at week 6","Time frame: 6 weeks"]
A=["Results 1:","Arm/Group Title: A","Arm/Group Description: Intervention",
   "Overall Number of Participants Analyzed: 20","Measure Type: Number","Unit of Measure: Participants  8"]
B=["Results 2:","Arm/Group Title: B","Overall Number of Participants Analyzed: 40",
   "Measure Type: Number","Unit of Measure: Participants  12"]
LINES=HEADER+A+B

def test_arm_binding():
    result=bundle(LINES,[10],"8/20*100=40","Completion was 40%")
    assert [e["line"] for e in result["evidence"]]==list(range(1,11))
    assert result["calculation"]["operands"][1]["line"]==8
    assert not bundle(LINES,[10,15],"8/40*100=20","Completion was 20%")["calculation"]
    assert not bundle(LINES,[10],"8/20*100=45","Completion was 45%")["calculation"]
    assert not bundle(LINES,[10],"8/20*100>15","Completion was high")["calculation"]

def test_multiple_contexts():
    assert bundle(LINES,[10,15],"12-8=4","Difference was 4")["calculation"]
    assert bundle(LINES,[10,15],"12>8","Higher")["calculation"]
    assert not bundle(HEADER+A+HEADER+B,[10,19],"12-8=4","Difference was 4")["calculation"]
    assert not bundle(LINES[:-1]+["Unit of Measure: Days  12"],[10,15],"12-8=4","Difference was 4")["calculation"]
    assert not bundle(LINES[:-2]+["Median","Unit of Measure: Participants  12"],[10,15],"12>8","Higher")["calculation"]
    assert not bundle(LINES+A,[10,21],"8/20*100=40","Completion was 40%")["calculation"]

def test_ordinary_text():
    lines=["The assay was run once.","Time frame: two weeks","Table 2. Control response and endpoints."]
    assert not bundle(lines,[1],"1=1","Claim")["links"]
    assert Search(lines).find("Why does Table 2 omit endpoints?",1)==[3]

def test_implicit_premise():
    docs=[dict(paper="X",lines=["Our control measurements are shown in Table 2."],
           comments={"r":"Why did the authors omit control measurements?"})]
    p=plan(docs)
    a=dict(label="F",lines=[1],reason="Control measurements appear in Table 2")
    response=dict(model=p["model"],plan=p["plan"],effort=p["effort"],answers={"r":a})
    def run():return apply(evaluate(docs),p,response)["claims"][0]
    assert run()["suggestion"]=="insufficient"
    a["target"]="omit control measurements"
    assert run()["suggestion"]=="contradicted" and run()["verdict"]=="insufficient"
    a["target"]="invented claim about controls"
    with pytest.raises(ValueError):run()

def test_referee(session):
    import json
    from test_review_skill import outline
    root,run=session
    outline(run)
    q=json.loads(run("reason --astra-plan"))
    assert "candidates" in q["tasks"]["W1"]
    first={uid:dict(label="F",lines=[1],reason="This disagrees with the source.") for uid in q["tasks"]}
    other={uid:dict(label="U",lines=[],reason="No finding.") for uid in q["tasks"]}
    def dump(name,answers):
        (root/name).write_text(json.dumps(dict(model=q["model"],effort=q["effort"],plan=q["plan"],answers=answers)))
    dump("one",first)
    dump("two",other)
    cmd=f"reason --astra-answers {root}/one --astra-counter {root}/two"
    rows=json.loads(run(cmd))["claims"]
    pending={p["uid"] for p in rows if p["host"]["proposal"]=="contradicted" and not p["premise"].endswith("?")}
    assert pending
    dump("judge",{k:dict(label="F",lines=[1],reason="A separate finding from the evidence.") for k in pending})
    resolved=json.loads(run(cmd+f" --astra-referee {root}/judge"))["claims"]
    for row in resolved:
        if row["uid"] in pending:
            assert row["suggestion"]=="contradicted" and row["verdict"]=="insufficient"
            assert not row["priority_alert"]
    dump("judge",{})
    run(cmd+f" --astra-referee {root}/judge","one referee answer")


def test_grouped_numbers_preserve_evidence_and_si_case():
    lines = LINES.copy()
    lines[7] = "Overall Number of Participants Analyzed: 2,000"
    lines[9] = "Unit of Measure: Participants  1,000"
    result = bundle(lines, [10], "1,000/2,000*100=50", "Completion was 50%")
    assert result["calculation"]["operands"][1]["line"] == 8
    assert "1,000" in str(result["evidence"])
    lines[9] = "Unit of Measure: mA  8"
    lines[14] = "Unit of Measure: MA  12"
    assert not bundle(lines, [10, 15], "12-8=4", "Difference was 4")["calculation"]
