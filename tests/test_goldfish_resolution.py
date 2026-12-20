"""Offline regressions for the December architecture audit."""
import json
import os
import sys
from unittest.mock import patch

import pymupdf
import pytest
from test_session_store import pilot, permit
from test_review_skill import cli, session, outline, verify
from test_review_queue import prepare, timing_support
import session_store
import host_review


def stage(root, run, key, answers, error=None):
    path = root / "incoming.json"
    path.write_text(json.dumps(dict(key=key, answers=answers)))
    return run(f"handoff stage {key['attempt']} --reply {path}", error)


def test_rendered_proof_and_history(pilot):
    root, run = pilot
    def seeded(cmd, *args):
        if cmd.startswith("reserve "):
            log = cli.load_log(root)
            log.audit["literature"]["C1"] = [dict(superseded=True, comparison="ARCHIVED",sha256="f"*64,
                locations=["p1"],published="2024",cutoff="2025",standing="current",relation="supports")]
            cli.save_log(log, root)
        return run(cmd, *args)
    key, answers = prepare((root, seeded))
    stage(root,run,key,answers)
    run('decision --abstain --confidence low --reason "Limited scope"')
    state = json.loads(run("resume"))
    assert state["investigation_complete"] and not state["complete"] and not state["export_allowed"]
    run(f"proofread --output {root}/plan.json")
    plan = json.loads((root/"plan.json").read_text())
    assert "ARCHIVED" not in plan["draft"] and any(k.startswith("draft/") for k in plan["statements"])
    checks = {k:dict(supported=True,references=plan["references"],reason="Confirmed baseline")
              for k in plan["statements"]}
    timing_support(plan, checks)
    (root/"verified.json").write_text(json.dumps(dict(plan=plan,checks=checks)))
    run(f"proofread --reply {root}/verified.json")
    run("finalize --no-evidence","proofread")
    with patch.object(cli,"format_review",return_value="An unchecked assertion."):
        run("finalize","proofread")
    run("finalize")
    assert next(root.glob("review.r*.md")).read_text().split("\n",1)[1] == plan["draft"]


def test_revoke_on_rename(pilot,tmp_path):
    root,_ = pilot
    replace = os.replace
    def revoke(src,dst):
        (tmp_path/"permit.json").unlink()
        return replace(src,dst)
    with patch.object(os,"replace",revoke), pytest.raises((ValueError,OSError)):
        session_store.publish(root,cli.load_log(root),"review.md","fixture")
    assert not list(root.glob("*r*.r*.md")) and not list(root.glob(".veridex-pending-*"))


def test_inventory_strength_and_unknown(pilot):
    root,run = pilot
    key,_ = prepare(pilot)
    run(f"handoff unknown {key['attempt']}")
    (root/"appendix.md").write_text("The 100 ms value is a warmup. No baseline was recorded.")
    (root/"inventory.json").write_text(json.dumps(dict(sources={"A":"appendix.md"},absence={})))
    run(f"inventory --record {root}/inventory.json")
    state = json.loads(run("resume"))
    assert "S1" in state["reopened"] and "S1/C1" not in cli.load_log(root).audit["checks"]
    assert state["assignments"]["unknown"] == 1


def test_migration_history(session,tmp_path):
    root,run = session
    run(f"init {tmp_path}/source.md --conference icml --contracts --force")
    root.chmod(0o700)
    outline(run)
    verify(run)
    original = cli.load_log(root).audit["decision"]
    run(f"migrate --permit {permit(tmp_path)} --destination {tmp_path}/new")
    data = cli.load_log(tmp_path/"new").audit
    assert data["legacy_history"]["decision"] == original and "decision" not in data


def test_retry_materialization(pilot):
    root, run = pilot
    key, answers = prepare(pilot)
    first = next(iter(answers))
    stage(root,run,key,{first:answers.pop(first)})
    run(f"handoff unknown {key['attempt']}")
    dest = root/"lost.json"
    real = type(dest).open
    def fail(path,*args,**kwargs):
        if path == dest:
            raise OSError("disk full")
        return real(path,*args,**kwargs)
    with patch.object(type(dest),"open",fail):
        run(f"reserve --budget 0 --retry {key['attempt']} --output {dest}","disk full")
    attempt, = json.loads(run("resume"))["unwritten"]
    run(f"reserve --reissue {attempt} --output {dest}")
    packet = json.loads(dest.read_text())
    assert first not in packet["tasks"] and packet["key"]["assignment"] == key["assignment"]
    assert "accepted" in stage(root,run,packet["key"],answers)


def test_retry_step(pilot):
    root, run = pilot
    cmd = "step --target C1 --why check --action compare --found matched --operation-id "
    one = run(cmd+"a")
    run(cmd+"b")
    assert run(cmd+"a") == one
    run(cmd.replace("compare","inspect")+"a","Conflicting operation ID")
    assert len(cli.load_log(root)._steps) == 2


def test_dissent(session,tmp_path):
    root,run=session
    root.rename(tmp_path/"legacy")
    grant=permit(tmp_path,actions=["review","export","delegate"],capabilities=["protected-local","cloud","images","fresh-context"])
    run(f"init {tmp_path}/source.md --contracts --conference icml --pilot --permit {grant}")
    key,rows=prepare(session)
    run(f"handoff cancel {key['attempt']}")
    run(f"reserve --budget 0 --role specialist --question S1/C1 --output {root}/special.json")
    specialist=json.loads((root/"special.json").read_text())["key"]
    evidence=dict(line=2,quote="Baseline 100 ms")
    stage(root,run,specialist,{"S1/C1":dict(status="unsupported",finding="Workload uncertain",evidence=[evidence])})
    run(f"reserve --budget 0 --output {root}/self.json")
    current=json.loads((root/"self.json").read_text())["key"]
    stage(root,run,current,rows,"Resolve every specialist")
    rows["synthesis"]["resolutions"]={specialist["assignment"]:dict(outcome="withdrawn",reason="Timing only",impact="Limited scope",**evidence)}
    assert "accepted" in stage(root,run,current,rows)


def test_required_challenge_survives_zero():
    _, chosen = host_review.pilot_cover([("a",3,1,"W1"),("b",1,1,"W2")],0,required={"a"})
    assert chosen == ("a",)


def test_pdf_restore(session,tmp_path):
    root,run = session
    root.rename(tmp_path/"legacy")
    pdf = tmp_path/"paper.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50,50),(tmp_path/"source.md").read_text())
        doc.save(pdf)
    run(f"init {tmp_path}/source.md --pdf {pdf} --confirm-pair --contracts --conference icml --pilot --permit {permit(tmp_path)}")
    run(f"snapshot --destination {tmp_path}/snap")
    moved = pdf.rename(tmp_path/"other.pdf")
    def restore(path):
        with patch.object(sys,"argv",["review_cli.py","--dir",str(tmp_path/"snap"),"restore","--destination",str(tmp_path/"restored"),"--pdf",str(path)]):
            cli.main()
    with pytest.raises(SystemExit):
        restore(tmp_path/"source.md")
    restore(moved)
    assert cli.load_log(tmp_path/"restored").audit["pdf_path"] == str(moved)


@pytest.mark.parametrize("command",[["resume"],["export"],["finalize"],["snapshot","--destination","unused"],
                                   ["restore","--destination","unused"],["migrate","--destination","unused","--permit","unused"]])
def test_denied_operations(pilot,tmp_path,command):
    from benchmarks.review_skill.validation.privacy import denied_read_probe
    root,_ = pilot
    permit(tmp_path,host_authorized=False)
    assert denied_read_probe(root,cli.__file__,command)["observed_protected_opens"] == 0
