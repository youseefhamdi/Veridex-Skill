import json
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"veridex"))
from retrieval import Graph, clauses
from calibration import benchmark
from panel import run, enrich
from reasoning import evaluate
from scientific import scientific_checks, inspect_pdf

DOC = dict(paper="p",lines=["Methods", "We used random seeds 12 and 14.",
           "Table 2. Ablation study", "Control 81%", "Results", "See Table 2 for results.",
           "Earlier work [2] used a different dataset.", "References", "[2] Prior work.",
           "Appendix A","Code and additional seeds are available."],
           comments={"u":"The authors did not report random seeds.", "v":"No ablation study is reported."})
TOOLS = dict(embed=None,rerank=None,nli=None)


def test_graph_and_recovery():
    g = Graph(DOC["lines"])
    assert g.edges[6][3]=="reference"
    assert g.edges[3][4]=="caption context"
    assert g.citations==[dict(line=7,number="2",entries=[9],status="linked")]
    assert 11 in g.entities["reproduction"]
    assert list(clauses("No seeds were given but the authors reported runtime."))==[
        "No seeds were given","the authors reported runtime."]
    assert "overlooked" in g.trace(DOC["comments"]["u"],[2])[0]["checks"][0]
    assert not g.trace("No seeds given", [8])
    result=enrich([DOC],evaluate([DOC]),TOOLS,SimpleNamespace(rust_index=None,bounds=None,exact_r=None))
    assert result["claims"][0]["verdict"]=="insufficient"
    for row in result["claims"]:
        for item in row["checks"]:
            assert {v["line"] for v in item["evidence"]}.isdisjoint(v["line"] for v in item["recovery"])
            for e in item["evidence"]+item["recovery"]:
                assert e["quote"]==DOC["lines"][e["line"]-1]


def test_blinded_recovery_and_meta(tmp_path):
    def call(role,reviews=(),answers=None):
        return run([DOC],SimpleNamespace(panel=role,reviews=reviews,astra_answers=answers,rust_index=None),TOOLS)
    def save(packet,labels):
        path=tmp_path/packet["role"]
        data={k:packet[k] for k in ("role","plan","model","effort")}
        data["answers"]={k:dict(label=v,lines=[2 if k=="u" else 3],
            reason=f'Check the specified passage in {packet["role"]} review.') for k,v in labels.items()}
        path.write_text(json.dumps(data))
        return path
    a=call("methodology")
    b=call("counter")
    assert a["plan"]!=b["plan"] and "reviews" not in b["tasks"]["u"]
    primary=save(a,{"u":"U","v":"F"})
    second=save(b,{"u":"T","v":"U"})
    prior=[primary,second]
    recovery=call("recovery",prior)
    assert set(recovery["tasks"])=={"u"}
    rescued=save(recovery,{"u":"F"})
    final=call("meta",prior+[rescued])
    assert set(final["tasks"]["u"]["reviews"])=={"methodology","counter","recovery"}
    report=call("meta",prior+[rescued],save(final,{"u":"F","v":"F"}))
    assert report["claims"][0]["agreement"]==["recovery"]
    assert report["claims"][0]["verdict"]=="insufficient"
    with pytest.raises(ValueError):
        call("counter",[primary])
    with pytest.raises(ValueError):
        call("meta",[primary,primary])
    data=json.loads(primary.read_text())
    data["plan"]="stale"
    primary.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        call("recovery",prior)


def test_calibration(tmp_path):
    def write(name, rows):
        path=tmp_path/name
        path.write_text("".join(json.dumps(dict(paper=p,uid=str(i),score=x,label=y))+"\n"
                                 for i,(p,x,y) in enumerate(rows)))
        return path
    train=write("train",[("a",.1,0),("b",.3,1),("a",.4,0),("b",.9,1)])
    test=write("test",[("c",.1,0),("c",.4,1),("d",.8,1)])
    report=benchmark(test,train)
    assert report["bins"][1]["probability"]==.5
    assert report["calibrated"]["recall"]==1
    with pytest.raises(ValueError,match="overlap"):
        benchmark(train,train)
    with pytest.raises(ValueError):
        benchmark(write("bad",[("e",float("nan"),0)]))


def test_scientific():
    rows=scientific_checks(["4 + 6 = 12","We used 4 + 6 = 12 examples."],[])
    assert len(rows)==1 and rows[0]["consistent"] is False


def test_regions():
    import pymupdf
    with pymupdf.open() as doc:
        page=doc.new_page()
        page.insert_text((20,50),"Table 1. Counts")
        for x in (30,130,230):
            page.draw_line((x,60),(x,120))
        for y in (60,90,120):
            page.draw_line((30,y),(230,y))
        for i,t in enumerate(["Group","Size","Adult","12"]):
            page.insert_text((40+100*(i%2),80+30*(i//2)),t)
        data=doc.tobytes()
    entry,=inspect_pdf(data)
    assert entry["captions"] and entry["tables"][0]["rows"]==[["Group","Size"],["Adult","12"]]


def test_rerank_and_nli_are_advisory():
    class Backend:
        def score(self, pairs):
            return [float(i) for i in range(len(pairs))]
    args=SimpleNamespace(rust_index=None,bounds=None,exact_r=None)
    raw=evaluate([DOC])
    before=[r["verdict"] for r in raw["claims"]]
    out=enrich([DOC],raw,dict(embed=None,rerank=Backend(),nli=Backend()),args)
    assert all("nli" in r["checks"][0]["evidence"][0] for r in out["claims"])
    assert before==[r["verdict"] for r in out["claims"]]


def test_numeric_context_and_recovery_pool():
    lines=[f"Method {i} latency was {i} ms." for i in range(1,36)]
    g=Graph(lines)
    claim="The method latency was 41 ms."
    candidates=g.find(claim)
    assert candidates==g.index.find(claim,10)
    assert len(g.find(claim,recovery=True))==15
    assert not set(candidates).intersection(g.find(claim,recovery=True))
    assert "compare measurement scope" in g.trace(claim,candidates)[0]["checks"]


def test_archived_source_is_not_a_gold_label():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"examples"))
    from replay_retrieval import score
    references={"u":dict(lines=[2]),"v":dict(lines=[])}
    report=score([DOC],references)
    assert report["comments"]==2 and report["with_citations"]==1
    assert report["results"]["recovery_25"]["complete"]==1
    with pytest.raises(ValueError):
        score([DOC],{"u":dict(lines=[100])})


def test_exact_interval_extremes_and_asymmetry():
    from scientific import exact_interval
    assert exact_interval(0,10)==pytest.approx([0,1-.025**.1])
    assert exact_interval(10,10)==pytest.approx([.025**.1,1])
    assert exact_interval(4,10)==pytest.approx([.12155226,.73762192])
    with pytest.raises(ValueError):
        exact_interval(2,1)
