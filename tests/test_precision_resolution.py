"""Focused offline regression cases for the precision audit."""
import json
from types import SimpleNamespace as NS

import pytest
from test_review_skill import session, cli
from test_review_queue import prepare, timing_support
from test_paired_review import DOC, response
from test_cloud import call, save
import audit
import calibration
import cloud_batch
import contracts
import dossier
import paired_review
import review_scope
import screening


def test_withdraw_keeps_source_owner():
    inventory = dict(sources={"A": {}}, absence={"W2": {"sources": ["A"]}},
                     exclusions={"W1": {"A": {}}, "W2": {"B": {}}})
    log = NS(audit=dict(inventory=inventory, checks={}, inventory_rechecks=["W1", "W2"]),
             review_outline=NS(strengths=[], questions=[], weaknesses=[NS(model_dump=dict), NS()]),
             claims=[], notes=[], questions=[])
    audit.withdraw(log, "W1")
    assert log.audit["issue_ids"] == {"W1": "I2"}
    assert log.audit["inventory_rechecks"] == ["W1"]
    assert inventory["exclusions"] == {"W1": {"B": {}}}
    assert "A" in review_scope.dependencies(inventory, "W1")
    inventory["exclusions"]["W1"]["A"] = {}
    with pytest.raises(ValueError, match="excluded"):
        review_scope.dependencies(inventory, "W1")


def test_invalid_needs_scoped_conflict(tmp_path):
    claim = NS(id="C1", status="invalid")
    row = dict(line=1, quote="no difference")
    doc = dict(record=dict(sections=[row]), files={}, concerns=[])
    for relation in ("supports", "narrows", "unavailable", "contradicts"):
        row["relation"] = relation
        assert list(dossier.issues(tmp_path, claim, doc))
    row["scope"] = "same baseline and split"
    assert not list(dossier.issues(tmp_path, claim, doc))


def test_limited_citation():
    c = NS(id="C1", type="citation", status="weak")
    log = NS(claims=[c], audit=dict(literature={"C1": [{"unavailable":"edition"}]}))
    assert audit.clean_scope(log)
    log.audit["literature"]["C1"].append({"relation": "contradicts"})
    assert not audit.clean_scope(log)


def test_signal_keeps_outcome():
    s = "We measured accuracy; all treated mice survived."
    result = screening.scan(NS(claims=[], audit={}), ["Background."]*7+[s],
                            reference=False, abstract=True)
    assert result["candidates"][-1]["excerpt"] == s
    assert result["workload"]["unique_lines"] == len({
        x["line"] for x in result["candidates"] + result["secondary"]})


def test_panel_needs_observation():
    f = dict(role="plot", panel="A", page=1, label="Figure 1")
    state = {"contracts":True, "dossiers":{"C1":{"record":{"figures":[f]}}}}
    assert list(contracts.coverage(state, ["C1"]))
    state["panel_reads"] = {"1":{"Figure 1":{"A":{"run":"A"}}}}
    assert not list(contracts.coverage(state, ["C1"]))


def test_lone_challenge_is_preserved(tmp_path):
    packets = paired_review.review([DOC], None)
    replies = {k:response(p, "F" if k=="counter" else "U") for k,p in packets.items()}
    path = tmp_path/"reply"
    path.write_text(json.dumps(replies))
    report = paired_review.review([DOC], path)
    assert report["pending_adjudication"] == ["x"]
    assert report["claims"][0]["suggestion"] == "insufficient"
    a = dict(label="F", clause=1, false_percent=99)
    assert paired_review.combine(a, dict(a, clause=2))[2] == "different premises"


def test_pure_request():
    request = "Could the authors report seed values?"
    docs = [dict(paper="p", lines=["Dataset summary."], comments={"W1":request})]
    answer = dict(label="F", target=request[:-1], lines=[1], reason="The paper already reports seeds.")
    row = cloud_batch.adjudicate(docs, {"W1":answer}, {"W1":.99})["claims"][0]
    assert row["gate"] == "question" and row["suggestion"] == "insufficient"


def test_two_part_scores(tmp_path):
    path = save(tmp_path, call())
    data = json.loads(path.read_text())
    a,b = data["answers"]["W1"]["parts"]
    a["error_score"] = .51
    b.update(label="F", category="contradiction", error_score=.99)
    path.write_text(json.dumps(data))
    row = call("--cloud-answers", path)["claims"][0]
    assert row["alert_score"] == .51 and row["uncalibrated_error_score"] == .99
    assert row["host"]["selected"]["target"] == a["target"]


def test_risk_ties_and_alerts(tmp_path):
    labels, report = tmp_path/"labels", tmp_path/"report"
    labels.write_text(json.dumps(dict(paper="p", uid="x", label=0)))
    report.write_text(json.dumps(dict(mode="cloud-host", confidential=False, claims=[
        dict(paper="p", uid="x", uncalibrated_error_score=.5, suggestion="insufficient",
             gate="host abstained")])))
    result = calibration.benchmark(labels, cloud_report=report)
    assert result["raw"]["fp"] == result["threshold_ties"] == result["abstentions"] == 1
    assert result["suggestions"]["fp"] == 0


def test_contract_proof(session, tmp_path):
    root, run = session
    run(f"init {tmp_path}/source.md --conference icml --contracts --force")
    assert set(json.loads(run("screen --source-only"))[0]) == {"start","lines"}
    run("profile --domain auto")

    def ordinary(cmd, *args):
        if cmd.startswith("reserve "):
            packet = json.loads(run("host_plan --budget 0"))
            packet["key"] = None
            (root/"task.json").write_text(json.dumps(packet))
            return
        return run(cmd, *args)

    _, answers = prepare((root, ordinary))
    plan = json.loads((root/"task.json").read_text())
    assert "trace_index" in plan["tasks"]["synthesis"]["input"]
    path = root/"host.json"
    span = dict(line=2, quote="Baseline 100 ms")
    answers["extract/1"]["spans"] = [span]
    for err in ("Resolve each extracted", None):
        path.write_text(json.dumps(dict(plan=plan["plan"], host="test", budget=0, answers=answers)))
        run(f"host_review --answers {path}", err)
        span.update(disposition="claim", claim="C1")
    run('decision --abstain --confidence low --reason "Limited scope"')
    run("finalize", "proofread")
    run(f"proofread --output {root}/proof.json")
    plan = json.loads((root/"proof.json").read_text())
    checks = {k:dict(supported=True, references=v["references"], reason="Timing checked")
              for k,v in plan["dependencies"].items()}
    timing_support(plan, checks)
    path.write_text(json.dumps(dict(plan=plan, checks=checks)))
    run(f"proofread --reply {path}")
    run("finalize --no-evidence", "proofread")
    run("finalize")
    run('decision --abstain --confidence low --reason "An unrelated new accusation"')
    run("finalize", "proofread")


def test_recovery_keeps_other_uncertain_parts(tmp_path):
    first = save(tmp_path, call())
    counter = save(tmp_path, call("--panel", "counter"), " Counter.")
    data = json.loads(first.read_text())
    data["answers"]["W1"]["parts"][1].update(label="U", category="uncertain", error_score=.5)
    first.write_text(json.dumps(data))
    assert "W1" in call("--panel","recovery","--reviews",first,counter)["tasks"]

def test_specialist_domain_scope(session,tmp_path):
    from test_session_store import permit
    from test_goldfish_resolution import stage
    root,run=session
    root.rename(tmp_path/"legacy")
    grant=permit(tmp_path,actions=["review","export","delegate"],capabilities=["cloud","protected-local","fresh-context"])
    run(f"init {tmp_path}/source.md --contracts --conference icml --pilot --permit {grant}")
    run("profile --domain engineering")
    key,answers=prepare(session)
    question="domain/engineering/C1"
    answer={question:dict(status="inapplicable",finding="This is a software timing reference.",
                          evidence=[dict(line=2,quote="Baseline 100 ms")])}
    assert "staged" in stage(root,run,key,answer)
    run(f"reserve --budget 0 --role specialist --question {question} --output {root}/specialist.json")
    specialist=json.loads((root/"specialist.json").read_text())["key"]
    assert "accepted" in stage(root,run,specialist,answer)

def test_external_only_contradiction(tmp_path):
    record=dict(sections=[],clauses=[dict(line=1,quote="Prior result",relation="contradicts",scope="same benchmark")])
    issues=dossier.issues(tmp_path,NS(id="C1",status="invalid"),dict(record=record,concerns=[]))
    assert "Anchor a contradiction" in next(issues)

def test_mixed_domain_plan_and_stage(session,tmp_path):
    from test_session_store import permit
    from test_goldfish_resolution import stage
    root,run=session
    root.rename(tmp_path/"legacy")
    grant=permit(tmp_path)
    run(f"init {tmp_path}/source.md --contracts --conference icml --pilot --permit {grant}")
    run("profile --domain ml")
    key,answers=prepare(session,assertion="The classifier uses constant memory")
    assert {"domain/cs/C1","domain/ml/C1"}<=answers.keys()
    check={"domain/cs/C1":dict(status="uncertain",finding="Memory use lacks a scaling study.")}
    assert "staged" in stage(root,run,key,check)

def test_domain_limited_export(monkeypatch,tmp_path):
    import host_review
    c=NS(id="C1",status="weak",type="citation")
    tasks={"domain/"+k+"/C1":{} for k in ("science","engineering")}
    plan=dict(tasks=tasks,missing=[],hashes={},pinned=[],deferred_extra_checks=[],budget=0,plan="test",blocked=[])
    monkeypatch.setattr(host_review,"plan",lambda *args,**kwargs:plan)
    log=NS(_session=None,claims=[c],audit=dict(no_weakness="Reviewed supplied sources only",
          decision={"abstain":True},literature={"C1":[{"unavailable":"source"}]}))
    answers={k:dict(status="uncertain",access_only=True,finding="Missing source edition") for k in tasks}
    host_review.apply_packet(log,tmp_path,dict(host="test",budget=0,plan="test",answers=answers))
    assert not list(host_review.issues(log,tmp_path))
    log.audit["decision"]["abstain"]=False
    assert len(list(host_review.issues(log,tmp_path)))==2
    log.audit["decision"]["abstain"]=True
    c.status="supported"
    assert len(list(host_review.issues(log,tmp_path)))==2

def test_unavailable_section_is_not_external():
    c=NS(id="C1",type="citation",status="weak")
    concerns=["clauses/1 unavailable"]
    log=NS(audit=dict(literature={"C1":[{"unavailable":"source"}]},dossiers={"C1":dict(concerns=concerns)}))
    assert audit.access_limited(log,c)
    concerns.append("sections/2 unavailable")
    assert not audit.access_limited(log,c)

@pytest.mark.parametrize("field",["appendix","supplement"])
def test_unavailable_critique(field):
    c=NS(id="C1",type="citation",status="weak")
    record=dict(critique=dict(outcome="uncertain",absence={field:"unavailable"}))
    log=NS(audit=dict(literature={"C1":[{"unavailable":"source"}]},dossiers={"C1":dict(record=record)}))
    assert not audit.clean_scope(NS(audit=log.audit,claims=[c]))

@pytest.mark.parametrize("field",["appendix","supplement"])
def test_other_claim_gap(field):
    c=NS(id="C1",type="citation",status="weak")
    other=NS(id="C2",type="empirical",status="supported")
    record=dict(critique=dict(outcome="uncertain",absence={field:"unavailable"}))
    log=NS(claims=[c,other],audit=dict(literature={"C1":[{"unavailable":"source"}]},dossiers={"C2":dict(record=record)}))
    assert not audit.clean_scope(log)

@pytest.mark.parametrize("record",[dict(critique=dict(outcome="sustained")),dict(figures=[dict(support="contradiction")])])
def test_no_clean_scope_with_objection(record,tmp_path):
    c=NS(id="C1",type="citation",status="weak")
    other=NS(id="C2",type="empirical",status="supported")
    entry=dict(record={},concerns=[])
    log=NS(claims=[c,other],audit=dict(literature={"C1":[{"unavailable":"source"}]},dossiers={"C2":entry}))
    assert audit.clean_scope(log)
    entry["record"]=record
    assert not audit.clean_scope(log)
    assert "Resolve" in next(dossier.issues(tmp_path,other,entry))

def test_structured_omission_is_unscored():
    docs=[dict(paper="x",lines=["Control measurements appear in Table 2."],
               comments={"r":"Why did the authors omit control measurements?"})]
    a=dict(label="F",target="omit control measurements",lines=[1],reason="The paper gives control measurements.")
    result=cloud_batch.adjudicate(docs,{"r":a},{"r":.99})
    assert result["unscored_requests"]==["r"]
    assert result["claims"][0]["suggestion"]=="insufficient"

def test_quantity_scope():
    import host_review
    row=dict(verdict="supported",evidence=dict(quote="10 ms"))
    log=NS(audit=dict(checks={"W1/C1":row,"W1/C2":row,"W1/C3":dict(row,premise=2),"S1/C1":row},
                      journal={"fit":dict(points=["S1"])}))
    assert host_review.quantity_sources(log,"W1/C1")==["W1/C1","W1/C2"]
    assert host_review.quantity_sources(log,"journal/fit")==["S1/C1"]
    assert len(host_review.quantity_sources(log,"summary"))==4

def test_independent_panel_result():
    f=dict(label="Figure 1",support="indeterminate",limitation="Unreadable axis")
    s=dict(section="Table 2",line=2,quote="Group A 80%",relation="supports",scope="Same run and group")
    record=dict(figures=[f],sections=[s])
    assert dossier.panel_gap(record,"supported")
    f.update(independent_section=1,independence="Independent results table with raw counts")
    assert not dossier.panel_gap(record,"supported")
    assert dossier.panel_gap(record,"invalid")
    s["section"]="Figure 1"
    assert dossier.panel_gap(record,"supported")

def test_per_premise_speedup():
    import arithmetic
    log=NS(claims=[NS(id=k,text="latency") for k in ("C1","C2")],review_outline=NS(summary=""),
           audit=dict(math={"C1":dict(operation="ratio",values=["20","10"]),
                            "C2":dict(operation="ratio",values=["30","10"])},
                      checks={"W1/C1":dict(premise=1),"W1/C2":dict(premise=2)}))
    def issues(a,b):
        item=NS(related_claims=["C1","C2"],text=f"A achieved {a}× speedup; B achieved {b}× speedup")
        return list(arithmetic.issues(log,[("W1",item)]))
    assert not issues(2,3)
    assert len(issues(3,2))==2
