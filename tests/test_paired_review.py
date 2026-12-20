import sys,json
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"veridex"))
import paired_review as pr

DOC=dict(paper="fixture",lines=["Test accuracy is 85 percent.","Appendix reports all seeds."],
         comments={"x":"The authors did not report the seeds."})

def response(p,label="F"):
    r=dict(id="x",label=label,clause=1,false_percent={"F":95,"T":8,"U":50}[label],
           reason="Appendix gives the seeds.",lines=[2])
    r.update(premise="did not report the seeds",correction="Appendix reports all seeds")
    if "defense" in p["schema"]["properties"]["rows"]["items"]["properties"]:
        r["defense"]="The abstract omits them."
    return [dict(batch=p["packets"][0]["batch"],rows=[r])]

def test_independent(tmp_path):
    packets=pr.review([DOC],None)
    answers={k:response(p) for k,p in packets.items()}
    path=tmp_path/"data.json"
    path.write_text(json.dumps(answers))
    row=pr.review([DOC],path)["claims"][0]
    assert row["suggestion"]=="contradicted" and row["paired"]["status"]=="agreement"
    answers["counter"]=response(packets["counter"],"T")
    path.write_text(json.dumps(answers))
    row=pr.review([DOC],path)["claims"][0]
    assert row["gate"]=="counter-review withheld" and row["suggestion"]=="insufficient"
    answers["counter"]=answers["recovery"]
    path.write_text(json.dumps(answers))
    with pytest.raises(ValueError,match="stale"):
        pr.review([DOC],path)

def test_calibration():
    curve=pr.reliability([(.2,0)]*10+[(.8,1)]*10)
    ps=[pr.adjust(i/100,curve) for i in range(101)]
    assert sorted(ps)==ps and ps[50]==.5 and 0<ps[0]<ps[-1]<1
    with pytest.raises(ValueError,match="overlap"):
        pr.decide([DOC],[],dict(sources=[pr.fingerprint(DOC)]))
    with pytest.raises(ValueError,match="Insufficient"):
        pr.reliability([(.8,1)]*20)

def test_counter_resolution():
    a=dict(label="F",false_percent=97,clause=1)
    b=dict(label="U",false_percent=50,clause=1)
    assert pr.combine(a,b)[0]==0 and pr.combine(b,a)[0]==1
    assert pr.combine(a,dict(b,label="T",false_percent=5,clause=2))[2]=="different premises"

def test_missing_defense():
    p=pr.packets([DOC])["recovery"]
    reply=response(p)[0]
    del reply["rows"][0]["defense"]
    with pytest.raises(ValueError,match="counter-reading"):
        pr.recovery.validate(p["packets"][0],reply)


def test_provider_refusal(tmp_path):
    packets=pr.review([DOC],None)
    answers={k:response(p) for k,p in packets.items()}
    path=tmp_path/"reply"
    for k in ("recovery","counter"):
        answers[k]=[dict(batch=packets[k]["packets"][0]["batch"],unavailable="provider refusal")]
        path.write_text(json.dumps(answers))
        if k=="recovery":
            r=pr.review([DOC],path)["claims"][0]
            assert r["paired"]["recovery"] is None and r["paired"]["status"]=="provider refusal"
        else:
            with pytest.raises(ValueError,match="No valid reading"):
                pr.review([DOC],path)

@pytest.mark.parametrize("change",["different","missing","wrong","request","same"])
def test_atomic_pair(tmp_path,change):
    doc=dict(DOC,lines=["Intro","The model uses 8 layers and 16 heads."],
             comments={"x":"The model uses 4 layers and 12 heads."})
    if change=="request":
        doc["comments"]["x"]="Please report the seed values."
    answers={k:response(p) for k,p in pr.review([doc],None).items()}
    for reading in answers.values():
        reading[0]["rows"][0].update(premise=doc["comments"]["x"][:-1] if change=="request" else "uses 4 layers",
                                     correction="uses 8 layers",reason="See the architecture description.")
    other=answers["counter"][0]["rows"][0]
    if change=="different": other.update(premise="12 heads",correction="16 heads")
    if change=="missing": del other["correction"]
    if change=="wrong":
        for reading in answers.values(): reading[0]["rows"][0]["correction"]="uses 9 layers"
    path=tmp_path/"reply"
    path.write_text(json.dumps(answers))
    result=pr.review([doc],path)
    assert (result["claims"][0]["suggestion"]=="contradicted") == (change=="same")
    assert result["unscored_requests"] == (["x"] if change=="request" else [])
