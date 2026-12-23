"""Recovery, proof variant and permission boundaries on synthetic sessions."""
import json
import os
import shlex
from io import StringIO
from unittest.mock import patch

import pytest
from test_review_skill import session, cli
from test_session_store import pilot, permit
from test_review_queue import verify_pilot_timing, prepare, timing_support
from test_goldfish_resolution import stage
import session_store


def test_interrupted_publication_recovery(pilot):
    root, _ = pilot
    log = cli.load_log(root)
    name = "review.r9.md"
    pending = root / f".veridex-pending-{log._session[0]}-{name}"
    pending.write_text("<!-- Veridex revision 9 -->\nFixture")
    os.link(pending, root / name)
    cli.load_log(root)
    assert not pending.exists() and not (root/name).exists()
    pending.write_text("<!-- Veridex revision 9 -->\nFixture")
    (root/name).write_text("Unrelated replacement")
    cli.load_log(root)
    assert (root/name).read_text() == "Unrelated replacement"


def test_confidential_evidence_omitted(session, tmp_path):
    root, run = session
    root.rename(tmp_path/"legacy")
    grant = permit(tmp_path, confidential=True)
    run(f"init {tmp_path}/source.md --contracts --confidential --conference icml --pilot --permit {grant}")
    def private(cmd,error=None):
        if cmd.split()[0] in cli.PRIVATE_WRITES:
            with patch.object(cli.sys,"stdin",StringIO(json.dumps(shlex.split(cmd)))):
                return run("private",error)
        return run(cmd,error)
    key, answers = prepare((root, private))
    stage(root,run,key,answers)
    private('decision --abstain --confidence low --reason "Scope limited"')
    run(f"proofread --output {root}/plan.json")
    plan = json.loads((root/"plan.json").read_text())
    assert plan["include_evidence"] is False
    checks = {k:dict(supported=True,references=plan["references"],reason="Baseline checked")
              for k in plan["statements"]}
    timing_support(plan, checks)
    (root/"reply.json").write_text(json.dumps(dict(plan=plan,checks=checks)))
    run(f"proofread --reply {root}/reply.json")
    assert "Timing study" not in run("finalize")
    assert "## Evidence" not in next(root.glob("review.r*.md")).read_text()


def test_repeated_publication_preserves_foreign_file(pilot):
    root,_ = pilot
    log=cli.load_log(root)
    name=session_store.publish(root,log,"review.md","fixture")
    (root/name).write_text("User edit")
    with pytest.raises(ValueError,match="differs"):
        session_store.publish(root,log,"review.md","fixture")
    assert (root/name).read_text()=="User edit"


@pytest.mark.parametrize("args",["show","retention","receipt","ready --public","reopen","host_plan","private",
                                 "inventory --record unused","reserve --output unused","proofread --output unused",
                                 "handoff cancel unused","read 1 5","audit","citations"])
def test_denied_entrypoints(pilot,tmp_path,args):
    from benchmarks.review_skill.validation.privacy import denied_read_probe
    root,_=pilot
    permit(tmp_path,host_authorized=False)
    assert denied_read_probe(root,cli.__file__,shlex.split(args))["observed_protected_opens"]==0


def test_late_specialist_rechecks_synthesis(session,tmp_path):
    root,run = session
    root.rename(tmp_path/"legacy")
    grant = permit(tmp_path,actions=["review","export","delegate"],capabilities=["cloud","protected-local","fresh-context"])
    run(f"init {tmp_path}/source.md --contracts --conference icml --pilot --permit {grant}")
    self_key,answers = prepare(session)
    question = "S1/C1"
    assert "staged" in stage(root,run,self_key,{question:answers.pop(question)})
    run(f"reserve --budget 0 --role specialist --question {question} --output {root}/specialist.json")
    specialist=json.loads((root/"specialist.json").read_text())["key"]
    evidence=dict(line=2, quote="Baseline 100 ms")
    dissent={question:dict(status="uncertain",finding="No matching workload",evidence=[evidence])}
    assert "accepted" in stage(root,run,specialist,dissent)
    assert "duplicate" in stage(root,run,specialist,dissent)
    stage(root,run,self_key,answers,"Closed assignment")
    run(f"reserve --budget 0 --output {root}/new.json")
    updated=json.loads((root/"new.json").read_text())
    assert question not in updated["tasks"] and "synthesis" in updated["tasks"]
    answers["synthesis"]["resolutions"]={specialist["assignment"]:dict(outcome="unresolved",reason="Missing workload",impact="Cannot select a rating",**evidence)}
    assert "accepted" in stage(root,run,updated["key"],answers)
    assert "Unresolved specialist" in run("resume")
    run('decision --abstain --confidence low --reason "Missing workload"')
    assert "Unresolved specialist" not in run("resume")


def test_inventory_changes_revalidate_retained_notes(pilot):
    from test_review_skill import outline,verify
    root, run = pilot
    outline(run)
    verify_pilot_timing(root, run)
    absence={"W1":dict(locations=["results"],terms=["timing"],expected=["ablation"],sources=["paper","A"])}
    (root/"appendix.md").write_text("The timing note is withdrawn.")
    (root/"inventory.json").write_text(json.dumps(dict(sources={"A":"appendix.md"},absence=absence)))
    run(f"inventory --record {root}/inventory.json")
    assert "S1" in json.loads(run("resume"))["pending_source_reviews"]
    assert "S1/N1" not in cli.load_log(root).audit["checks"]
    verify_pilot_timing(root, run)
    task = json.loads(run("host_plan --budget 0"))["tasks"]["S1/N1"]
    assert task["source_versions"]["A"]["digest"]


def test_dispatch_gate_on_every_registered_session_command(pilot,tmp_path):
    from benchmarks.review_skill.validation.privacy import denied_dispatch_probe
    root,_ = pilot
    permit(tmp_path,host_authorized=False)
    result = denied_dispatch_probe(root,cli.__file__)
    assert {"export","restore","handoff","migrate","private"} <= set(result["commands"])
    assert result["observed_protected_opens"] == 0
