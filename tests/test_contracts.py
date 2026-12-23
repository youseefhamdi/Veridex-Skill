import json
import pytest
from test_review_skill import session, cli, outline, verify
from test_integration import packet, submit


def strict(session,tmp_path):
    root,run=session
    run(f"init {tmp_path}/source.md --contracts --force")
    outline(run)
    verify(run)
    (root/"ref.txt").write_text("The study tested a different system.")
    (root/"out.csv").write_text("time\n100\n")
    rec=packet()
    rec["sections"][1]["scope"]="Same timing split and baseline as the abstract"
    rec["contract"]=dict(sections=["abstract","results","supplement"],clauses=["2x speedup"],
                         runs=["R1","R2"],objections=["overclaim"],component="A")
    rec["artifacts"][0].update(config="config.txt",revision="v2")
    (root/"config.txt").write_text("batch 1")
    rec["artifacts"][1]["missing"]="not supplied"
    rec["ablation"]=dict(changed=["A","B"],line=2,quote="100 ms")
    return root,run,rec


def test_contract_roundtrip(session,tmp_path):
    root,run,rec=strict(session,tmp_path)
    run("export","Missing evidence contract C1")
    submit(root,run,rec)
    verify(run)
    p=json.loads(run("host_plan --budget 0"))
    assert {"obligation/C1/method","obligation/C1/dataset","alternative/C1/1",
            "revision/C1/1","artifact/C1/2","clause/C1/1"} <= p["tasks"].keys()
    def answer():
        rows={k:dict(status="supported",finding="Checked the evidence map against the cited passages")
              for k in p["tasks"]}
        rows["extract/1"]["spans"] = [dict(line=3, quote="2x speedup", disposition="claim", claim="C1")]
        f=root/"host.json"
        f.write_text(json.dumps(dict(host="Codex",budget=0,plan=p["plan"],answers=rows)))
        run(f"host_review --answers {f}")
        run("decision --confidence medium --reason checked")
    answer()
    run("export", "proofread")
    from contract_proof import check_timing_report
    check_timing_report(root, run)
    run("export")
    assert "joint ablation" in (root/"review.md").read_text()
    run("update_claim --id C1 --status supported --reason yes")
    assert "Reconcile dossier" in run("audit")
    (root/"config.txt").write_text("batch 2")
    run("host_plan","changed or missing")


@pytest.mark.parametrize("key",["clauses","sections","replies","artifacts","alternatives"])
def test_incomplete(session,tmp_path,key):
    root,run,rec=strict(session,tmp_path)
    rec[key].pop()
    submit(root,run,rec,"contract")


def test_history_and_identity(session,tmp_path):
    root,run,rec=strict(session,tmp_path)
    submit(root,run,rec)
    submit(root,run,rec)
    rec["replies"][0]["response"]="updated"
    submit(root,run,rec)
    log=cli.load_log(root)
    assert len(log.audit["map_history"]["C1"])==1
    assert log.audit["map_history"]["C1"][0]["record"]["replies"][0]["response"]=="corrected"
    rec["artifacts"][1]["run"]="R1"
    submit(root,run,rec,"duplicate")
    rec["artifacts"].pop()
    rec["contract"]["runs"].pop()
    submit(root,run,rec,"withdraw")


def test_display_coverage():
    import contracts
    audit=dict(contracts=True,displays={"1":{"F":{"status":"match"}}})
    assert list(contracts.coverage(audit,["C1"]))
    audit["dossiers"]={"C1":{"record":{"figures":[dict(page=1,label="F",role="plot")]}}}
    assert any("panel_read" in e for e in contracts.coverage(audit,["C1"]))
    audit["dossiers"]["C1"]["record"]["figures"][0]["panel"]="A"
    audit["panel_reads"]={"1":{"F":{"A":{"run":"plot1"}}}}
    assert list(contracts.coverage(audit,["C1"]))==[]


def test_unavailable_and_joint(session,tmp_path):
    root,run,r=strict(session,tmp_path)
    r["sections"]=r["sections"][:1]
    r["contract"].update(sections=["abstract"],clauses=[])
    r["clauses"]=[]
    submit(root,run,r)
    assert cli.load_log(root).audit["dossiers"]["C1"]["concerns"]==["joint ablation or no isolated component test"]
    r["ablation"]["changed"]=["A"]
    submit(root,run,r)
    assert not cli.load_log(root).audit["dossiers"]["C1"]["concerns"]
    r["artifacts"][0]["config"]="../elsewhere"
    submit(root,run,r,"local")


def test_missing_map_private(session,tmp_path):
    root,run=session
    run(f"init {tmp_path}/source.md --force --contracts --confidential")
    outline(run)
    verify(run)
    data=json.loads(run("receipt"))
    assert data["contracts"] and not data["maps"] and data["blockers"]
    run(f"host_plan --output {root}/tasks.json")
    assert "Missing evidence contract C1" in json.loads((root/"tasks.json").read_text())["missing"]
    run("finalize","Missing evidence contract")
