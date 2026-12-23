"""Regressions for the second-round session/CLI/security audit (23 Dec 2026)."""

from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import io
import json
import os
import shlex
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from test_review_skill import cli, session, outline, verify
from test_session_store import pilot, permit
from test_review_queue import prepare, timing_support
from test_goldfish_resolution import stage
import audit
import discovery
import review_scope
import second_pass
import session_policy


def invoke(args):
    out = StringIO()
    with patch.object(sys, "argv", ["review_cli.py", *args]), \
            redirect_stdout(out), redirect_stderr(out):
        try:
            cli.main()
            code = 0
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def test_stable_challenge_evidence_binding():
    check = dict(evidence=dict(line=2, quote="Baseline 100 ms"), premise=None,
                 assertion="Baseline is 100 ms", rationale="first", challenge="one",
                 verdict="uncertain", binding="b" * 64)
    base = second_pass.challenge_binding(check)
    changed = dict(check, rationale="second", challenge="two", verdict="supported")
    assert second_pass.challenge_binding(changed) == base
    changed_evidence = dict(check, evidence=dict(line=2, quote="proposed 80 ms"))
    assert second_pass.challenge_binding(changed_evidence) != base


def test_challenge_prose_rewrite_requires_new_evidence(pilot):
    root, run = pilot
    key, _ = prepare(pilot)
    run(f"handoff cancel {key['attempt']}")
    budget = 2
    run(f"reserve --budget {budget} --output {root}/challenge.json")
    packet = json.loads((root / "challenge.json").read_text())
    challenge = next((k for k in packet["tasks"] if k.startswith("challenge/")), None)
    assert challenge == "challenge/S1/C1"
    answers = {
        k: dict(status="supported", finding="Checked source", spans=[], sources=["S1/C1"])
        for k in packet["tasks"]
    }
    answers[challenge] = dict(status="uncertain", finding="Not settled")
    assert "accepted" in stage(root, run, packet["key"], answers)
    run('verify S1 C1 --line 2 --quote "Baseline 100 ms" --challenge "Reworded prose only" '
        '--rationale "Different rationale wording" --verdict supported')
    run(f"reserve --budget {budget} --output {root}/again.json", "requires new evidence")
    assert not (root / "again.json").exists()
    run("profile --domain ml --adaptive")
    run(f"reserve --budget {budget} --output {root}/adaptive.json")
    adaptive = json.loads((root / "adaptive.json").read_text())
    assert challenge in adaptive["tasks"]
    supported = {
        k: dict(status="supported", finding="Checked source", spans=[], sources=["S1/C1"])
        for k in adaptive["tasks"]
    }
    stage(root, run, adaptive["key"], supported, "requires new evidence")


def test_duplicate_self_reserve_renders_dissent_and_invalidates_proof(pilot):
    root, run = pilot
    key, rows = prepare(pilot)
    rows["synthesis"]["status"] = "uncertain"
    rows["synthesis"]["finding"] = "Contradictory evidence seen"
    assert "accepted" in stage(root, run, key, rows)
    run(f"reserve --budget 0 --output {root}/again.json", "requires new evidence")
    run("reopen")
    run(f"reserve --budget 0 --output {root}/next.json")
    second = json.loads((root / "next.json").read_text())
    rows = {k: dict(status="supported", finding="Baseline timing is explicit", spans=[])
            for k in second["tasks"]}
    rows["synthesis"]["finding"] = "Resolved contradiction"
    assert "accepted" in stage(root, run, second["key"], rows)
    log = cli.load_log(root)
    assert any(entry["task"] == "synthesis" for entry in log.audit["dissent"])
    run('decision --abstain --confidence low --reason "Limited scope"')
    run(f"proofread --output {root}/proof.json")
    plan = json.loads((root / "proof.json").read_text())
    assert "Host dissent synthesis" in plan["draft"]
    assert "Contradictory evidence seen" in plan["draft"]
    assert "Resolved contradiction" in plan["draft"]
    edited = cli.load_log(root)
    edited.audit["host_review"]["answers"]["synthesis"]["finding"] = "Edited finding"
    cli.save_log(edited, root)
    assert not review_scope.verified(cli.load_log(root), root)


def test_plain_reopen_clears_carried_staged_answers(pilot):
    root, run = pilot
    key, rows = prepare(pilot)
    first = "S1/C1"
    assert first in rows
    assert "staged" in stage(root, run, key, {first: rows[first]})
    question = next(k for k in rows if k != first)
    run(f"reopen --question {question}")
    run("reopen")
    run(f"reserve --budget 0 --output {root}/next.json")
    tasks = json.loads((root / "next.json").read_text())["tasks"]
    assert first in tasks


def test_failed_legacy_export_cleans_temp_and_exports(session):
    root, run = session
    outline(run)
    verify(run)
    log = cli.load_log(root)
    cli.write_review(log, str(root), "first.md", True)
    before_files = {p.name for p in root.iterdir()}
    before_exports = list(cli.load_log(root).audit["exports"])
    log = cli.load_log(root)
    with patch.object(cli.os, "replace", side_effect=OSError("disk full")), \
            pytest.raises(OSError):
        cli.write_review(log, str(root), "second.md", True)
    assert {p.name for p in root.iterdir()} == before_files
    assert cli.load_log(root).audit["exports"] == before_exports
    assert not (root / "second.md").exists()


def test_private_local_literature_receipt(session, tmp_path, monkeypatch):
    root, run = session
    run(f"init {tmp_path}/source.md --force --confidential")
    run('add_claim --text "Two groups" --section Intro --claim_type citation')
    article = root / "local.txt"
    article.write_text("Two groups.")
    payload = [
        "literature", "C1", "--source-file", str(article), "--query", "groups",
        "--passage", "Two groups.", "--comparison", "matched", "--published",
        "2025-01-02", "--as-of", "2025-03-01", "--relation", "supports",
        "--standing", "current",
    ]
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    output = run("private")
    assert output.strip() == "Private write completed"
    assert "Two groups." not in output
    row = cli.load_log(root).audit["literature"]["C1"][0]
    assert row["sha256"] and row["locations"] and row["relation"] == "supports"
    bad = ["literature", "C1", "--comparison", "SECRET-PRIVATE",
           "--url", "https://example.org"]
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(bad)))
    out = run("private", "Private write rejected")
    assert "SECRET-PRIVATE" not in out


def test_unknown_panel_read_label_is_rejected_without_mutation(session, tmp_path):
    import pymupdf
    root, run = session
    pdf = tmp_path / "figure.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((30, 60), "Figure 1. Timing")
        doc.save(pdf)
    run(f"init {tmp_path}/source.md --pdf {pdf} --confirm-pair --contracts --force")
    before = cli.load_log(root).audit
    run('panel_read 1 "Figure 9" --panel A --axes right --legend base '
        '--denominator cases --unit ms --uncertainty none --readout 1 --run R1',
        "Unknown display")
    after = cli.load_log(root).audit
    assert not after.get("panel_reads") and after["pages"] == before["pages"]


def test_step_operation_id_does_not_invalidate_decision(pilot):
    root, run = pilot
    key, rows = prepare(pilot)
    stage(root, run, key, rows)
    run('decision --abstain --confidence low --reason "Limited scope"')
    run(f"proofread --output {root}/p1.json")
    run("step --target C1 --why retry --action compare --found matched --operation-id tok1")
    run(f"proofread --output {root}/p2.json")
    assert json.loads((root / "p2.json").read_text())["draft"] == \
        json.loads((root / "p1.json").read_text())["draft"]
    run("step --target C1 --why retry --action compare --found different --operation-id tok1",
        "Conflicting operation ID")
    assert "step_operations" not in cli.load_log(root).audit


def test_public_pilot_finalize_renders_steps_md(pilot):
    root, run = pilot
    key, rows = prepare(pilot)
    stage(root, run, key, rows)
    run('decision --abstain --confidence low --reason "Limited scope"')
    run(f"proofread --output {root}/proof.json")
    plan = json.loads((root / "proof.json").read_text())
    assert "untrusted" in plan["summary_review"].lower()
    assert all("untrusted" in t["instruction"].lower() for t in
               json.loads(run("host_plan --budget 0"))["tasks"].values())
    checks = {k: dict(supported=True, references=plan["references"], reason="Verified")
              for k in plan["statements"]}
    timing_support(plan, checks)
    (root / "proofed.json").write_text(json.dumps(dict(plan=plan, checks=checks)))
    run(f"proofread --reply {root}/proofed.json")
    run("finalize")
    steps = root / "steps.md"
    assert steps.is_file() and "**Why now.** baseline" in steps.read_text()
    log = cli.load_log(root)
    plan = discovery.plan(log, root, 0)
    assert all("untrusted" in t["instruction"].lower() for t in plan["tasks"].values())


def test_shared_parent_rejected_for_confidential_and_pilot(tmp_path, pilot):
    source = tmp_path / "source.md"
    source.write_text("Baseline 100 ms.\n")
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o755)
    code, out = invoke(["--dir", str(shared / "session"), "init", str(source), "--confidential"])
    assert code and "owner-only" in out and not (shared / "session").exists()
    grant = permit(tmp_path)
    code, out = invoke(["--dir", str(shared / "pilot"), "init", str(source), "--pilot", "--contracts",
                        "--conference", "icml", "--permit", str(grant)])
    assert code and "owner-only" in out and not (shared / "pilot").exists()
    root, run = pilot
    code, out = invoke(["--dir", str(root), "snapshot", "--destination", str(shared / "snap")])
    assert code and "owner-only" in out and not (shared / "snap").exists()


def test_unsafe_policy_and_source_modes_rejected(session, tmp_path):
    root, run = session
    source = tmp_path / "source.md"
    source.write_text("Baseline 100 ms.\n")
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps(dict(
        role="author", host_authorized=True, actions=["review"],
        checked="2025-02-02", retention="session")))
    policy.chmod(0o666)
    code, out = invoke(["--dir", str(tmp_path / "badpolicy"), "init", str(source),
                        "--policy", str(policy)])
    assert code and "owner" in out.lower()
    assert not (tmp_path / "badpolicy").exists()
    link = tmp_path / "policy-link.json"
    link.symlink_to(policy)
    policy.chmod(0o600)
    code, out = invoke(["--dir", str(tmp_path / "badlink"), "init", str(source),
                        "--policy", str(link)])
    assert code and not (tmp_path / "badlink").exists()
    source.chmod(0o666)
    code, out = invoke(["--dir", str(tmp_path / "badsource"), "init", str(source),
                        "--confidential"])
    assert code and not (tmp_path / "badsource").exists()


def test_malformed_confidential_state_does_not_echo_input(session, tmp_path):
    root, run = session
    run(f"init {tmp_path}/source.md --force --confidential")
    marker = "SYNTHETIC_STATE_SECRET_4a7f"
    state_path = root / "review_log.json"
    data = json.loads(state_path.read_text())
    data["claims"] = [dict(id="C1", text="x", section="s", type="empirical",
                           issues=marker)]
    state_path.write_text(json.dumps(data))
    for args in (["--dir", str(root), "receipt"],
                 ["--dir", str(root), "show"],
                 ["--dir", str(root), "private"]):
        code, out = invoke(args)
        assert code and marker not in out
    with patch.object(sys, "stdin", io.StringIO('["add_note","--text","x","--section","s"]')):
        code, out = invoke(["--dir", str(root), "private"])
    assert code and marker not in out


def test_public_steps_symlinks_do_not_touch_external_files(session, tmp_path):
    root, run = session
    victim = tmp_path / "victim.txt"
    victim.write_text("SAFE")
    steps = root / "steps.jsonl"
    if steps.exists():
        steps.unlink()
    steps.symlink_to(victim)
    run("step --target C1 --why x --action y --found SECRET", "regular file")
    assert victim.read_text() == "SAFE"
    steps.unlink()
    victim2 = tmp_path / "victim2.txt"
    victim2.write_text("SAFE2")
    (root / "steps.md").symlink_to(victim2)
    (root / "steps.jsonl").write_text(json.dumps(dict(
        step=1, target="C1", why="x", action="y", found="z", ops=[])) + "\n")
    with pytest.raises(ValueError, match="regular file"):
        cli.render_steps(str(root))
    assert victim2.read_text() == "SAFE2"


def test_reserved_derived_names_and_usage_parse_error(session, tmp_path):
    for name in ("verification_usage.jsonl", "panel-deadbeef.png",
                 "0001.sha256", "review.r3.md"):
        with pytest.raises(ValueError, match="Reserved"):
            session_policy.check_file(tmp_path, tmp_path / name, new=True)
    root, run = session
    run(f"init {tmp_path}/source.md --force --confidential")
    run(f"host_plan --budget 0 --output {root}/verification_usage.jsonl", "Reserved")
    (root / "verification_usage.jsonl").write_text("{not json\n")
    out = run("verification_usage", "Invalid verification usage ledger")
    assert "Traceback" not in out


def test_confidential_marker_must_be_regular_and_owned(session, tmp_path):
    root, run = session
    run(f"init {tmp_path}/source.md --force --confidential")
    marker = root / ".confidential"
    outside = tmp_path / "outside-marker"
    outside.write_text("x")
    marker.unlink()
    marker.symlink_to(outside)
    code, out = invoke(["--dir", str(root), "receipt"])
    assert code and "regular file" in out


def test_confidential_pilot_direct_prose_rejected_private_works(session, tmp_path, monkeypatch):
    root, run = session
    root.rename(tmp_path / "legacy")
    grant = permit(tmp_path, confidential=True)
    run(f"init {tmp_path}/source.md --contracts --confidential --conference icml "
        f"--pilot --permit {grant}")
    marker = "SYNTHETIC_ARGV_TOKEN_9c2e"
    out = run(f'add_claim --text {marker} --section Results --claim_type empirical',
              "private stdin wrapper")
    assert marker not in out
    assert not cli.load_log(root).claims
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(
        ["add_claim", "--text", marker, "--section", "Results", "--claim_type", "empirical"])))
    assert run("private").strip() == "Private write completed"
    assert cli.load_log(root).claims[0].text == marker


def test_second_pass_model_configurable(monkeypatch):
    assert second_pass.DEFAULT_MODEL == "gpt-6.3-astra"
    monkeypatch.setenv("VERIDEX_SECOND_PASS_MODEL", "custom-model")
    assert second_pass.model_name() == "custom-model"
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(finish_reason="stop",
                                 message=SimpleNamespace(content=json.dumps(
                                     dict(status="supported", finding="ok"))))],
        model="custom-model",
    )
    second_pass.request(client, second_pass.POINT, {"x": 1})
    assert client.chat.completions.create.call_args.kwargs["model"] == "custom-model"

def test_pilot_export_trims_page_cache_and_keeps_panels(session, tmp_path):
    import pymupdf
    from test_review_skill import PAPER
    root, run = session
    root.rename(tmp_path / "legacy")
    grant = permit(tmp_path)
    pdf = tmp_path / "paper.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 60), PAPER)
        doc.save(pdf)
    run(f"init {tmp_path}/source.md --pdf {pdf} --confirm-pair --contracts "
        f"--conference icml --pilot --permit {grant}")
    run('visual 1 --status clear --finding "Baseline timing figure"')
    assert (root / "pages" / "0001.png").exists()
    key, rows = prepare((root, run))
    rows = {
        k: (dict(status="clear", finding="Page inspected")
            if k.startswith("page/") else v)
        for k, v in rows.items()
    }
    stage(root, run, key, rows)
    crop = root / "pages" / ("panel-" + "a" * 64 + ".png")
    crop.write_bytes(b"panel crop")
    run('decision --abstain --confidence low --reason "Limited scope"')
    run(f"proofread --output {root}/proof.json")
    plan = json.loads((root / "proof.json").read_text())
    checks = {k: dict(supported=True, references=plan["references"], reason="Verified")
              for k in plan["statements"]}
    timing_support(plan, checks)
    (root / "proofed.json").write_text(json.dumps(dict(plan=plan, checks=checks)))
    run(f"proofread --reply {root}/proofed.json")
    run("finalize")
    assert not (root / "pages" / "0001.png").exists()
    assert not (root / "pages" / "0001.sha256").exists()
    assert crop.read_bytes() == b"panel crop"

def test_confidential_pilot_snapshot_restore_preserves_private_marker(session, tmp_path):
    root, run = session
    root.rename(tmp_path / "legacy")
    grant = permit(tmp_path, confidential=True)
    run(f"init {tmp_path}/source.md --pilot --contracts --confidential --conference icml "
        f"--permit {grant}")
    run(f"snapshot --destination {tmp_path}/snap")
    code, out = invoke(["--dir", str(tmp_path / "snap"), "restore",
                        "--destination", str(tmp_path / "restored")])
    assert code == 0, out
    assert cli.load_log(tmp_path / "restored").audit["confidential"]
    assert (tmp_path / "restored" / ".confidential").stat().st_mode & 0o077 == 0
