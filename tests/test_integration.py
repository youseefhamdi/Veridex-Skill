import json
import pytest
from test_review_skill import cli, session, outline, verify
import science


def comparison():
    base = dict(metric="latency", unit="ms", split="test", cohort="all", run="A")
    return dict(**base, kind="comparison", id="timing", values=["100","80"],
                operation="ratio", expected="1.25", tolerance="0", line=2,
                quote="Baseline 100 ms, proposed 80 ms.",
                contexts=[dict(base,row=row,column="time") for row in ("baseline","ours")])


def test_scope_and_conversion(session, tmp_path):
    root, run = session
    outline(run)
    r = comparison()
    path = tmp_path/"rec.json"
    r["contexts"][0]["cohort"] = "selected"
    path.write_text(json.dumps(r))
    assert "cohort" in run(f"science C1 --record {path}")
    result = cli.load_log(root).audit["science"]["C1"]["timing"]
    assert result["status"] == "conflict" and result["arithmetic"] == "consistent"
    r = comparison()
    r["contexts"][1]["unit"] = "s"
    r.update(values=["100","0.08"],quote="100 ms and 0.08 s")
    assert science.comparison(r)[0] == "consistent"
    r["contexts"][1]["unit"] = "MS"
    with pytest.raises(ValueError,match="unit"):
        science.comparison(r)
    r["contexts"] = [{}]
    with pytest.raises(ValueError,match="contexts"):
        science.comparison(r)


def packet():
    return dict(types=["method","dataset"], sections=[
        dict(section="abstract",line=3,quote="2x speedup",relation="supports"),
        dict(section="results",line=2,quote="100 ms, proposed 80 ms",relation="contradicts"),
        dict(section="supplement",relation="unavailable")],
        alternatives=[dict(explanation="different hardware",test="inspect device IDs")],
        clauses=[dict(text="2x speedup",source="ref.txt",version="v1",line=1,
                      quote="different system",relation="narrows")],
        artifacts=[dict(run="R1",figure="Fig 1",file="out.csv"),dict(run="R2",figure="Fig 2")],
        replies=[dict(objection="overclaim",response="corrected",line=2,quote="100 ms")])


def prepare(session):
    root,run=session
    outline(run)
    verify(run)
    (root/"ref.txt").write_text("The study tested a different system.")
    (root/"out.csv").write_text("time\n100\n")
    return root,run


def submit(root,run,data,error=None):
    (root/"record.json").write_text(json.dumps(data))
    return run(f"dossier C1 --record {root}/record.json",error)


def test_dossier_binding(session):
    root,run=prepare(session)
    rec = packet()
    rec["sections"][1]["scope"] = "Same baseline on matching inputs"
    submit(root,run,rec)
    assert "Verify W1/C1" in run("audit")
    verify(run)
    run("export")
    report=(root/"review.md").read_text()
    assert "R2" in report and "overclaim" in report and "unavailable" in report
    run('update_claim --id C1 --status supported --reason "Matches"')
    assert "Reconcile dossier C1" in run("audit")
    (root/"ref.txt").write_text("changed")
    (root/"out.csv").unlink()
    assert run("audit").count("changed or missing") >= 2


@pytest.mark.parametrize("field,value,error",[
    ("clauses",[dict(text="a",relation="supports")],"source"),
    ("sections",[dict(section="results",line=2,quote="wrong",relation="supports")],"Quote"),
    ("artifacts",[dict(run="R",figure="F",file="../source.md")],"local"),
    ("types",["unknown"],"type"),
    ("figures",[dict(page=1,label="Figure 1",role="plot")],"display"),
    ("replies",[dict(objection="a",response="b",line=9,quote="no")],"line")])
def test_bad_packet(session,field,value,error):
    root,run=prepare(session)
    submit(root,run,dict(packet(),**{field:value}),error)


def test_confidential_packet(session,tmp_path):
    root,run=session
    run(f"init {tmp_path}/source.md --force --confidential")
    prepare(session)
    other=tmp_path/"record.json"
    other.write_text(json.dumps(packet()))
    run(f"dossier C1 --record {other}","inside")
    assert "overclaim" not in submit(root,run,packet())
    assert "overclaim" not in run("receipt")


def test_delta_and_dispute(session,tmp_path):
    root,run=session
    run(f"init {tmp_path}/source.md --force --rigorous")
    prepare(session)
    rec=packet()
    submit(root,run,rec)
    verify(run)
    def plan():
        return json.loads(run("host_plan --budget 0"))
    def answer(p,change=False,error=None):
        rows={k:dict(status="supported",finding="checked against local sources") for k in p["pending"]}
        if change:
            rows["map/C1"]["status"]="uncertain"
        target=root/"response.json"
        target.write_text(json.dumps(dict(host="Codex",budget=0,plan=p["plan"],answers=rows,reuse=p["reusable"])))
        run(f"host_review --answers {target}",error)
    p=plan()
    assert "clause/C1/1" in p["tasks"] and "ablation" in str(p["tasks"]["map/C1"])
    answer(p)
    rec["alternatives"][0]["test"]="check Appendix B"
    submit(root,run,rec)
    verify(run)
    run("export","Stale host")
    q=plan()
    assert "S1/N1" in q["reusable"]
    assert {"synthesis","W1/C1","map/C1"} <= set(q["pending"])
    answer(q,True)
    assert "map/C1" in plan()["pending"]
    answer(plan(),False,"new evidence")
    answer(plan(),True)
    answer(plan(),True)
    assert "map/C1" in plan()["blocked"]
    answer(plan())
    run("export","unresolved for map")


def test_visual_route(session):
    import dossier
    root,run=prepare(session)
    rec=dict(packet(),figures=[dict(page=1,label="Figure 1",role="plot")])
    f=root/"packet.json"
    f.write_text(json.dumps(rec))
    audit=dict(pages={"1":"v1/1"},displays={"1":{"Figure 1":{"status":"match"}}})
    data=dossier.read(root,f,(root/"paper.md").read_text().splitlines(),audit)
    assert "legend" in dossier.prompts(data)["figures"][0]["check"]


def test_disagreeing_sections_and_rounding(session):
    root,run=prepare(session)
    rec=packet()
    rec["sections"]=[dict(section="abstract",line=2,quote="100 ms",relation="supports",value="100",measure="time"),
                     dict(section="results",line=2,quote="80 ms",relation="supports",value="80",measure="time")]
    rec["clauses"]=[]
    submit(root,run,rec)
    assert "time" in str(cli.load_log(root).audit["dossiers"]["C1"]["concerns"])
    rec["sections"][1]["value"]="81"
    submit(root,run,rec,"value")
    import dossier
    with pytest.raises(ValueError,match="precision"):
        dossier.disagreements([dict(measure="rate",value="90",quote="90.00%")])
    assert not dossier.disagreements([dict(measure="rate",value="90"),dict(measure="rate",value="89.6")])
    assert dossier.disagreements([dict(measure="rate",value="90"),dict(measure="rate",value="89.4")])


def test_uncertain_context(session,tmp_path):
    root,run=session
    run(f"init {tmp_path}/source.md --force --rigorous")
    outline(run)
    r=comparison()
    del r["contexts"]
    path=root/"rec.json"
    path.write_text(json.dumps(r))
    run(f"science C1 --record {path}")
    run("update_claim --id C1 --status supported --reason yes")
    assert "matched operand contexts" in run("audit")


def test_convert_after_range_validation():
    r=comparison()
    for context in r["contexts"]:
        context["unit"]="s"
    r.update(operation="difference",values=["0.08","0.1"],expected="-20",
             quote="from 0.1 to 0.08 seconds")
    assert science.comparison(r)[0]=="consistent"


def test_missing_evidence_is_not_refutation(session):
    root,run=prepare(session)
    rec=packet()
    rec["sections"].pop(1)
    rec["clauses"]=[dict(text="scope",relation="unavailable")]
    submit(root,run,rec)
    assert "Missing evidence" in run("audit")


def test_changed_reference_stops_reuse(session):
    root,run=prepare(session)
    submit(root,run,packet())
    verify(run)
    (root/"ref.txt").write_text("new text")
    run("host_plan","changed or missing")
    assert "changed or missing" in run("audit")
    rec=packet()
    rec["clauses"]=[dict(text="test",relation="unavailable",source=["foo"])]
    submit(root,run,rec,"source")
