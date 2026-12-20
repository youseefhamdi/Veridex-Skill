import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]/"veridex"
sys.path.insert(0,str(ROOT))
from calibration import benchmark, metrics
from evidence_paths import relations, citation_checks
from retrieval import Graph
from panel import enrich
from reasoning import evaluate
from scientific import rust_ranks, cell_spans, axis_candidates

LINES = ["We show improvement in Experiment 1 on Dataset A versus baseline B, see Table 2 [1].",
         "Table 2. Comparison", "Accuracy 91% (95% CI 85–95%).", "References", "[1] Source."]
CLAIM = "The model accuracy decreased and the authors did not report confidence intervals."


def test_graph_and_excerpts():
    graph = Graph(LINES)
    links = relations(graph)
    assert [[1,"experiment"],[2,"table"],[3,"metric"]] in links["paths"]
    assert [[2,"table"],[3,"metric"],[3,"confidence_interval"]] in links["paths"]
    assert any(e["target"]==[5,"citation"] and e["basis"]=="support unverified" for e in links["edges"])
    assert citation_checks(graph,{},None)[0]["support"]=="unverified"
    class NLI:
        def score(self,pairs):
            assert pairs==[("Source passage",LINES[0])]
            return [dict(entailment=.3,neutral=.6,contradiction=.1)]
    assert citation_checks(graph,{"1":"Source passage"},NLI())[0]["nli"]["neutral"]==.6
    assert "nli" not in citation_checks(Graph(LINES+["[1] Duplicate"]),{"1":"Source passage"},NLI())[0]


def test_clauses_and_interpretation():
    doc = dict(paper="p",lines=LINES+["Appendix A","Accuracy increased on the test set."],comments={"c":CLAIM})
    args = SimpleNamespace(rust_index=None,bounds=None,exact_r=None)
    result = enrich([doc],evaluate([doc]),dict(nli=None,embed=None,rerank=None),args)
    row, = result["claims"]
    first, second = row["checks"]
    for item in row["checks"]:
        a,b = item["span"]
        assert CLAIM[a:b]==item["clause"]
    assert any("check interpretation of direction" in l["checks"] for l in first["leads"])
    assert any("check overlooked evidence" in l["checks"] for l in second["leads"])
    assert row["verdict"]=="insufficient"


def test_native_parity(tmp_path):
    if not all(shutil.which(tool) for tool in ("rustc","g++")):
        pytest.skip("Native compilers unavailable")
    rust,cpp = tmp_path/"terms",tmp_path/"evidence"
    subprocess.run(["rustc",ROOT/"native/terms.rs","-o",rust],check=True)
    subprocess.run(["g++","-std=c++17",ROOT/"native/evidence.cpp","-o",cpp],check=True)
    graph = Graph(LINES)
    assert relations(graph,rust)==relations(graph)
    other = Graph(LINES,native=cpp)
    query = "Accuraccy"
    graph.fuzzy = other.fuzzy = rust_ranks(rust,LINES,[query,CLAIM])
    assert graph.find(query)==other.find(query) and 3 in other.find(query)
    assert graph.find(CLAIM)==other.find(CLAIM)
    cells = [[(0,0,20,10),None],[(0,10,10,20),(10,10,20,20)]]
    assert cell_spans(cells,cpp)==cell_spans(cells)
    assert cell_spans(cells)[0]["columns"]==[0,2]


def test_plot_projections():
    pix = SimpleNamespace(width=8,height=8,samples=bytes(0 if i%8==1 or i//8==6 else 255 for i in range(64)))
    axes = axis_candidates(pix,"cpu")
    assert axes["horizontal"]==[[6,7]] and axes["vertical"]==[[1,2]]


def test_paired_targets(tmp_path):
    def cases(tp,fp):
        return [(int(i<tp),1) for i in range(372)]+[(int(i<fp),0) for i in range(372)]
    def save(name,rows):
        path = tmp_path/name
        path.write_text("".join(json.dumps(dict(paper="p",uid=str(i),score=x,label=y))+"\n"
                                for i,(x,y) in enumerate(rows)))
        return path
    old = save("old",cases(92,26))
    now = save("now",cases(205,36))
    report = benchmark(now,baseline=old)
    assert report["changes"]["errors_gained"]==113
    assert report["baseline"]["fpr"]==pytest.approx(26/372)
    assert report["raw"]["targets"]["phase_1"]["passed"]
    assert not metrics(cases(205,37),.5)["targets"]["phase_1"]["passed"]
    assert metrics(cases(317,16),.5)["targets"]["advanced"]["passed"]
    assert not metrics([(1,1)],.5)["targets"]["advanced"]["passed"]
    with pytest.raises(ValueError,match="match"):
        benchmark(now,baseline=save("bad",[(0,1)]))


def test_table_context_and_decimal_loss():
    from scientific import percentage_check
    from evidence_paths import table_context
    g = Graph(["TABLE III","Cohort","9/60 unavailable","15.0%","TABLE IV","99%"])
    assert [r["line"] for r in table_context(g,[1,3])]==[4]
    assert percentage_check([["150%","31 .4%"]],"15.0% 31.4%")==dict(
        status="inspect original",grid_only=["150"],source_only=["15.0"])
    assert percentage_check([["15%"]],"15.0%")["status"]=="same values"
