"""Exercise the host protocol with synthetic responses and no provider credentials."""
import argparse
import json
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"veridex"))
import astra_review

DOC=dict(paper="p",lines=["Training used 10 examples.","Appendix A. The seed was 42.",
    "Evaluation used 20 examples.","A validation subset was kept separate."],
    comments={"W1":"The authors did not report a seed but the authors used 20 examples for evaluation.",
              "W2":"The training set had 10 examples."})


def call(*args,doc=DOC,host="codex",model="gpt-6.3-astra",private=False):
    p=argparse.ArgumentParser()
    astra_review.options(p)
    ns=p.parse_args(["--cloud",host,"--cloud-model",model,"--cloud-case","W1",*map(str,args)])
    ns._confidential=private
    return astra_review.dispatch([doc],ns)


def save(tmp,pkt,suffix=""):
    response={k:pkt[k] for k in ("plan","host","model","role","confidential")}
    response["answers"]={}
    for uid,task in pkt["tasks"].items():
        a,b=task["clauses"]
        response["answers"][uid]=dict(parts=[
            dict(target=a,label="F",category="neglect",error_score=.91,evidence=[dict(line=2,quote="seed was 42")],
                 reason="The appendix states the seed."+suffix,alternative="It is absent in the main text."),
            dict(target=b,label="T",category="supported",error_score=.04,evidence=[dict(line=3,quote="20 examples")],
                 reason="Evaluation used twenty examples.",alternative="Training used ten examples.")])
    path=tmp/(pkt["role"]+".json")
    path.write_text(json.dumps(response))
    return path


def test_cross_host_review(tmp_path):
    packet=call()
    assert set(packet["tasks"])=={"W1"} and "sources" not in packet
    first=save(tmp_path,packet)
    counter=call("--panel","counter",host="opencode",model="opencode/test-free")
    second=save(tmp_path,counter," Counter.")
    args=["--panel","meta","--reviews",first,second]
    meta=call(*args)
    assert meta["tasks"]["W1"]["reviews"]["counter"]["model"]=="opencode/test-free"
    result=call(*args,"--cloud-answers",save(tmp_path,meta," Meta."))
    row,=result["claims"]
    assert row["host"]["host"]=="codex" and row["suggestion"]=="contradicted"
    assert row["verdict"]=="insufficient" and row["uncalibrated_error_score"]==.91
    assert row["agreement"]==["evidence","counter"]
    assert call("--panel","recovery","--reviews",first,second)["tasks"]=={}


@pytest.mark.parametrize("change",["quote","label","missing","score","host","confidential","plan","rank"])
def test_reject_invalid_answer(tmp_path,change):
    path=save(tmp_path,call())
    data=json.loads(path.read_text())
    parts=data["answers"]["W1"]["parts"]
    if change=="quote": parts[0]["evidence"][0]["quote"]="fabricated"
    elif change=="label": parts[0]["label"]="T"
    elif change=="missing": parts.pop()
    elif change=="score": parts[0]["error_score"]=float("nan")
    elif change=="rank": parts[0]["evidence"]*=2
    else: data[change]="wrong"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        call("--cloud-answers",path)


def test_binding_and_private_boundary(tmp_path):
    path=save(tmp_path,call(private=True))
    b=save(tmp_path,call("--panel","counter",private=True,host="opencode",model="opencode/test-free")," Counter.")
    with pytest.raises(ValueError,match="confidential"):
        call("--panel","meta","--reviews",path,b,private=True)
    with pytest.raises(ValueError,match="stale"):
        call("--cloud-answers",path,private=True,doc=dict(DOC,lines=DOC["lines"]+["New evidence."]))
    with pytest.raises(ValueError):
        call(model="ollama/local")
    with pytest.raises(ValueError):
        call("--astra-plan")


def test_expanded_query(tmp_path):
    f=tmp_path/"q"
    f.write_text(json.dumps({"W1":["validation subset"]}))
    packet=call("--cloud-queries",f)
    assert packet["plan"]!=call()["plan"]
    assert 4 in packet["tasks"]["W1"]["candidates"]


def test_blind_scoring(tmp_path):
    from calibration import benchmark
    path=save(tmp_path,call())
    result=call("--cloud-answers",path)
    f=tmp_path/"report"
    f.write_text(json.dumps(result))
    labels=tmp_path/"labels"
    labels.write_text(json.dumps(dict(paper="p",uid="W1",label=1)))
    assert benchmark(labels,cloud_report=f)["raw"]["tp"]==1
    f.write_text(json.dumps(dict(result,confidential=True)))
    with pytest.raises(ValueError,match="non-confidential"):
        benchmark(labels,cloud_report=f)


@pytest.mark.parametrize("archive",["veridex.zip","veridex-compact.zip"])
def test_packaged_cloud_without_models(archive,tmp_path):
    import subprocess
    from zipfile import ZipFile
    with ZipFile(Path(__file__).resolve().parents[1]/archive) as z:
        z.extractall(tmp_path)
    root=tmp_path/"veridex"
    cli=[sys.executable,"-B",str(root/"review_cli.py")]
    if "compact" in archive:
        with ZipFile(root/"review.zip") as z:
            assert "local_models.py" not in z.namelist()
        assert b"--cloud-model" in subprocess.check_output(cli+["guide","CLOUD"])
    else:
        assert (root/"CLOUD.md").exists() and not (root/"local_models.py").exists()
    source=tmp_path/"cases"
    source.write_text(json.dumps(DOC))
    command=cli+["reason_batch","--input",str(source),"--cloud","opencode",
                 "--cloud-model","opencode/test-free","--cloud-case","W1"]
    packet=json.loads(subprocess.check_output(command))
    answer=save(tmp_path,packet)
    result=json.loads(subprocess.check_output(command+["--cloud-answers",str(answer)]))
    assert result["claims"][0]["host"]["model"]=="opencode/test-free"
    assert result["claims"][0]["challenged_targets"]==["The authors did not report a seed"]
    for flag in ("--model","--embed","--rerank","--nli"):
        assert subprocess.run(command+[flag,"./weights"],capture_output=True).returncode!=0


@pytest.mark.parametrize("role",["vision","tables","citations"])
def test_missing_scientific_support(tmp_path,role):
    path=save(tmp_path,call("--panel",role))
    with pytest.raises(ValueError,match="PDF page|linked supplied"):
        call("--panel",role,"--cloud-answers",path)


@pytest.mark.parametrize("label,score",[("F",.01),("T",.9),("U",.8),("F",True)])
def test_score_polarity(label,score):
    from cloud_batch import consistent
    with pytest.raises(ValueError):
        consistent(label,score)


def test_screen(tmp_path):
    import cloud_batch as cb
    doc=dict(DOC,comments={"W1":DOC["comments"]["W1"]})
    packet=cb.screen([doc],None)["packet"]
    row=dict(id="W1",clause=1,label="F",false_percent=95,lines=[2],reason="Appendix A gives seed 42.")
    reply=dict(batch=packet["batch"],rows=[row])
    path=tmp_path/"answer"
    path.write_text("```json\n"+json.dumps(reply)+"\n```")
    result=cb.screen([doc],path)
    assert result["claims"][0]["uncalibrated_error_score"]==.95
    for bad in ([],[row,row],[dict(row,lines=[55])],[dict(row,false_percent=4)],
                [dict(row,clause=0)],[dict(row,id="x")],[list(row.values())]):
        with pytest.raises(ValueError):
            cb.validate(packet,dict(reply,rows=bad))
    for text in ['{"a":1,"a":2}', '{"rows":[', '[] extra']:
        with pytest.raises(ValueError):
            cb.decode(text)
    with pytest.raises(ValueError):
        cb.screen([dict(doc,lines=doc["lines"]+["new"])],path)


def test_borderless_rows():
    from scientific import numeric_rows
    words=[(x,y,x+20,y+8,t) for y,name,num in [(171,"Pooled","467"),(180,"Fresh-boot","395")]
           for x,t in [(174,name),(346,num),(426,num)]]
    assert [[w["text"] for w in r["words"]] for r in numeric_rows(words[::-1])]==[
        ["Pooled","467","467"],["Fresh-boot","395","395"]]


def test_page_alignment(tmp_path):
    doc=dict(DOC,_pages=2,_pdf="source",_layout={2:(1,),3:(2,)})
    path=save(tmp_path,call("--panel","tables",doc=doc))
    data=json.loads(path.read_text())
    a,b=data["answers"]["W1"]["parts"]
    a["page"]=b["page"]=1
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError,match="inspected"):
        call("--panel","tables","--cloud-answers",path,doc=doc)
    b["page"]=2
    path.write_text(json.dumps(data))
    call("--panel","tables","--cloud-answers",path,doc=doc)


def test_claude_code_identity():
    result=call(host="claude-code",model="fixture")
    assert result["host"]=="claude-code"
