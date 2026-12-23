import json
import pytest
from test_review_skill import session, outline
from reasoning import evaluate, audit
from grounding import signals,candidates
from semantic import Index

def check(lines,claim):
    return evaluate([dict(paper="P",lines=lines,comments={"x":claim})])["claims"][0]

@pytest.mark.parametrize("a,b,expected",[
    ("−5%","+5%","contradicted"),("0.5%",".5%","supported"),
    ("1,000 ms","1000 ms","supported"),("1 s","1000 ms","supported"),
    ("10% in adults","20% in children","insufficient"),("2 mg","2 kg","contradicted"),
    ("about 8%","9%","insufficient"),("7% at 3 weeks","8% at 5 weeks","insufficient")])
def test_quantities(a,b,expected):
    prefix="The measured assay response was "
    assert check([prefix+a],prefix+b)["verdict"]==expected
    if expected!="contradicted":
        assert not signals(prefix+b,dict(quote=prefix+a,shared=3,coverage=.7))

def test_order():
    lines=["The trial included adult participants.","The trial used random allocation.",
           "The authors did not report survival data.","Why did the trial only include adults?"]
    assert lines[0] in [p["premise"] for p in candidates(Index(lines)," ".join(lines))]

def test_logic():
    rule="If the signal is high, then the switch is on."
    claim="The signal is high."
    assert check([rule,"The switch is on."],claim)["verdict"]=="insufficient"
    assert check([rule,"The switch is not on."],claim)["verdict"]=="contradicted"
    assert check([rule,claim,"The signal is not high."],"The switch is on.")["verdict"]=="insufficient"
    r=check([rule,claim,"If the switch is on, then the lamp is bright."],"The lamp is bright.")
    assert r["verdict"]=="supported" and set(r["edges"][0]["lines"])=={1,2,3}
    assert check(["The team did not record energy."],"The team recorded energy.")["verdict"]=="contradicted"
    assert check(["No events occurred."],"Two events occurred.")["verdict"]=="contradicted"
    assert check(["Some events occurred."],"All events occurred.")["verdict"]=="insufficient"

def test_calculation():
    data=["The rate rose from 25% to 50%."]
    assert check(data,"The rate rose by 25 percentage points.")["verdict"]=="supported"
    assert check(data,"The rate rose by 25%.")["verdict"]=="contradicted"
    assert check(data,"The rate rose by 100%.")["verdict"]=="supported"

def test_sections():
    lines=["Abstract","Response was 60%.","Results","Response was 65%."]
    assert check(lines,"Response was 65%.")["verdict"]=="insufficient"
    conflict=list(audit(lines))[0]
    assert conflict["other_line"]==2 and conflict["line"]==4
    assert not list(audit(["Abstract","Response was 60% in adults.","Results","Response was 65% in children."]))

def test_reason_session(session):
    root,run=session
    outline(run)
    old=(root/"review_log.json").read_bytes()
    assert json.loads(run("reason"))["claims"][0]["uid"]=="W1"
    assert old==(root/"review_log.json").read_bytes()

def test_model_counterevidence(monkeypatch):
    def infer(items,*args,**kwargs):
        items[0]["evidence"][0]["contradiction"]=.99
        items[0]["evidence"][1]["entailment"]=.96
    monkeypatch.setattr("reasoning.infer",infer)
    r=evaluate([dict(paper="p",lines=["Weighted response was strong."],
                     comments={"1":"Weighted response was weak."})],"fake")
    assert r["claims"][0]["suggestion"]=="insufficient"

def test_table_and_clauses():
    lines=["Abstract","Accuracy for A was 94%.","Table 1","| Metric | A | B |","|---|---|---|","| Accuracy | 96% | 94% |"]
    row=list(audit(lines))[0]
    assert row["header_line"]==4 and row["quote"]==lines[-1] and row["other_line"]==2
    out=check(lines,"Accuracy for A was 94%. Accuracy for A was 90%.")
    assert out["verdict"]=="insufficient"
    assert [p["verdict"] for p in out["parts"]]==["supported","contradicted"]

@pytest.mark.parametrize("sep",[", ","; "," (",": "])
def test_statistics_punctuation(sep):
    result=check([],f"The test gave t(42) = 0.72{sep}p = .001"+(")" if "(" in sep else ""))
    assert result["verdict"]=="contradicted"

def test_interval():
    lines=["The 95% confidence interval for the ratio was [0.78, 1.30]."]
    assert check(lines,"The 95% confidence interval for the ratio excludes 1.")["verdict"]=="contradicted"
    assert check(lines,"The 90% confidence interval for the ratio excludes 1.")["verdict"]=="insufficient"

@pytest.mark.parametrize("compact",[True,False])
def test_installed_pdf_to_reasoning(tmp_path,compact):
    from zipfile import ZipFile
    from pathlib import Path
    import pymupdf
    import subprocess
    import sys
    archive=Path(__file__).resolve().parents[1]/("veridex-compact.zip" if compact else "veridex.zip")
    with ZipFile(archive) as z:
        z.extractall(tmp_path)
    source=tmp_path/"sample.pdf"
    with pymupdf.open() as pdf:
        page=pdf.new_page()
        for i,line in enumerate(["Abstract","The response was 41%.","Results","The response was 32%.",
                                 "The test gave t(50) = 0.83, p = .002."]):
            page.insert_text((40,50+40*i),line)
        pdf.save(source)
    cmd=[sys.executable,"-B",str(tmp_path/"veridex/review_cli.py"),"--dir",str(tmp_path/"review")]
    subprocess.run(cmd+["init",str(source),"--contracts"],check=True,cwd=tmp_path,capture_output=True)
    payload=json.loads(subprocess.check_output(cmd+["reason"],cwd=tmp_path))
    assert {"test","cross-section"}<={x["kind"] for x in payload["audits"] if x["verdict"]=="contradicted"}
