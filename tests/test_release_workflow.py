"""Synthetic checks for the documented contract workflow and session boundaries."""
import io
import json
import socket
import sys
from unittest.mock import patch

import pymupdf
import pytest

from test_review_skill import session, cli, outline, verify
from test_contracts import strict, submit
from test_integration import comparison
import reconciliation


LINES = [
    "Split design study", "We claim independent test evaluation.",
    "Methods: The training split excludes all test subjects.",
    "Results: The test split selected the checkpoint and measured final performance.",
]


def setup(folder):
    (folder / "checked.md").write_text("\n".join(LINES) + "\n")
    with pymupdf.open() as doc, pymupdf.open() as scan:
        page = doc.new_page(width=455, height=135)
        for i, line in enumerate(LINES):
            page.insert_text((15, 25 + i * 27), line, fontsize=11)
        image = page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")
        scan.new_page(width=455, height=135).insert_image(page.rect, stream=image)
        scan.save(folder / "scan.pdf")


def test_scans_and_modes(session, tmp_path):
    root, run = session
    setup(tmp_path)
    scan = tmp_path/"scan.pdf"
    before = (root/"review_log.json").read_bytes()
    run(f"init {scan} --contracts --force", "No usable text")
    paired = f"init {tmp_path}/checked.md --pdf {scan} --contracts --force"
    run(paired, "--confirm-pair")
    assert (root/"review_log.json").read_bytes() == before
    run(paired + " --confirm-pair")
    assert json.loads(run("receipt"))["textless_pages"] == 1
    assert "host_review" in run("audit")
    run("ready --contracts --public", '"mode_match": true')
    run("ready --contracts --confidential", '"mode_match": false')
    for cmd in ("export", "finalize"):
        run(cmd, "host_review")
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((25, 25), "We propose a method.")
        pdf.new_page().draw_line((25, 25), (150, 25))
        pdf.save(tmp_path/"mixed.pdf")
    assert "visually: 2" in run(f"init {tmp_path}/mixed.pdf --contracts --force")
    assert json.loads(run("receipt"))["pages"] == 2
    # A different transcript cannot silently enter the contract workflow.
    run(f"init {tmp_path}/source.md --pdf {scan} --contracts --force", "--confirm-pair")
    broken = tmp_path/"main.tex"
    broken.write_text(r"Results. \input{absent}")
    run(f"init {broken} --contracts --force")
    assert "Incomplete LaTeX source" in run("audit")
    run("ready --contracts --public", '"mode_match": true')
    for cmd in ("export", "finalize"):
        run(cmd, "Incomplete LaTeX source")
    (tmp_path/"absent.tex").write_text("We report timing.")
    run(f"init {broken} --contracts --force")
    assert "Incomplete LaTeX source" not in run("audit")


def test_policy_before_read_and_private_operations(session, tmp_path, monkeypatch):
    root, run = session
    policy = tmp_path/"policy.json"
    row = dict(role="assigned", host_authorized=False, actions=["review"],
               checked="2025-02-02", retention="session")
    policy.write_text(json.dumps(row))
    cmd = f"--contracts --confidential --assigned --policy {policy} --force"
    run(f"init missing.pdf {cmd}", "does not authorize")
    policy.write_text(json.dumps(dict(row, host_authorized=True)))
    run(f"init missing.pdf {cmd}", "Assigned review blocked")
    policy.write_text(json.dumps(dict(row, role="author", host_authorized=True)))
    run(f"init {tmp_path}/source.md {cmd.replace('--assigned', '')}")
    assert cli.load_log(root).audit["policy"]["role"] == "author"
    marker = "SYNTHETIC-TOKEN-NEVER-ECHO"

    def private(*args, fail=False):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(args)))
        with patch.object(sys, "argv", ["review_cli.py", "--dir", str(root), "private"]):
            assert marker not in run("private", "Private write rejected" if fail else None)

    with patch.object(socket.socket, "connect", side_effect=AssertionError) as outbound:
        private("add_claim", "--text", marker, "--claim_type", "novelty", "--section", "Results")
        private("literature", "C1", "--comparison", marker)
        private("literature", "C1", "--comparison", marker, "--url", "https://example.org", fail=True)
        private("second_pass", "--allow-upload", fail=True)
        private("host_plan", "--output", str(root/"private.json"))
        private("host_plan", "--output", str(tmp_path/"outside.json"), fail=True)
        assert not (tmp_path/"outside.json").exists()
        assert marker not in run("receipt") + run("verification_usage") + run("retention")
        outbound.assert_not_called()
    packet = json.loads((root/"private.json").read_text())
    for flag in ({}, {"confidential": False}, {"confidential": 1}):
        (root/"answer.json").write_text(json.dumps(dict(plan=packet["plan"], **flag)))
        run(f"host_review --answers {root}/answer.json", "confidentiality mismatch")
    assert json.loads(run("retention"))["previous"] >= 1
    root.chmod(0o755)
    try:
        run("receipt", "owner-only")
    finally:
        root.chmod(0o700)


def test_private_input_containment(session, tmp_path):
    root, run = session
    run(f"init {tmp_path}/source.md --force --confidential")
    outline(run)
    outside = tmp_path/"test.json"
    outside.write_text(json.dumps(comparison()))
    run(f"science C1 --record {outside}", "inside")
    link = root/"link.json"
    link.symlink_to(outside)
    run(f"science C1 --record {link}", "inside")
    run(f"host_review --answers {link}", "inside")
    r = comparison()
    r.update(kind="paired", commit="a"*40, config="../test.json",
             partitions="partitions.json", results="results.csv")
    (root/"check.json").write_text(json.dumps(r))
    run(f"science C1 --record {root}/check.json", "inside")
    assert not cli.load_log(root).audit.get("science")


def test_candidate_scope_exclusion_and_language(session, tmp_path):
    root, run = session
    paper = tmp_path/"check.md"
    paper.write_text("We improve accuracy and reduce latency.\nThe test split selected the checkpoint.\n"
                     "References\nWe propose a method.\n## Appendix A\nWe prove the bound.\n"
                     "تحسنت الدقة.\n准确率提高。成本降低。")
    run(f"init {paper} --force --contracts")
    run('add_claim --text "Accuracy improves" --section Abstract --claim_type method')
    submit(root, run, dict(types=["method"], contract=dict(sections=["abstract"], clauses=[], runs=[], objections=[]),
                          sections=[dict(section="abstract", line=1, quote="improve accuracy", relation="supports")],
                          alternatives=[dict(explanation="selection", test="check split")]))
    screen = json.loads(run("screen"))
    rows = screen["candidates"]
    assert [r["line"] for r in rows] == [1, 1, 2, 6, 7, 8, 8]
    assert rows[0]["anchored_claims"] == ["C1"] and not rows[1]["anchored_claims"]
    assert rows[1]["same_line_only"] == ["C1"] and len({r["id"] for r in rows}) == len(rows)
    for row in rows:
        assert paper.read_text().splitlines()[row["line"]-1][row["start"]:row["end"]] == row["excerpt"]
    run("screen_exclude missing --reason background", "Unknown candidate")
    action = "screen_exclude " + rows[1]["id"]
    run(action + " --reason background")
    assert 1 not in json.loads(run("screen"))["unanchored_lines"]
    run(action + " --undo")
    assert json.loads(run("screen")) == screen


def test_surviving_bindings_and_stable_identity(session):
    root, run = session
    outline(run)
    run('outline --section weaknesses --content "Baseline ratio unsupported" --claims C1')
    verify(run)
    run('verify W2 C1 --line 2 --quote "Baseline 100 ms" --challenge units --rationale measured --verdict supported')
    old = cli.load_log(root).audit
    run("remove W1")
    new = cli.load_log(root).audit
    assert new["issue_ids"]["W1"] == old["issue_ids"]["W2"]
    assert new["checks"]["W1/C1"] == old["checks"]["W2/C1"]
    assert new["withdrawn"][0]["id"] == old["issue_ids"]["W1"]
    run("export", "fresh decision")
    run('outline --section weaknesses --content "New baseline question" --claims C1')
    assert cli.load_log(root).audit["issue_ids"]["W2"] not in old["issue_ids"].values()
    run('update_claim --id C1 --status weak --reason unresolved')
    run("remove W2")
    assert "Verify W1/C1" in run("audit")


def test_review_of_criticism(session, tmp_path):
    root, run, rec = strict(session, tmp_path)
    critique = dict(proposition="No timing", population="test", comparator="baseline",
                    counterexample="Methods", consequence="speed unknown", reversal="matching timing",
                    contrary=dict(line=2, quote="Baseline 100 ms"), outcome="answered")
    rec["critique"] = critique
    submit(root, run, rec)
    cmd = 'verify W1 C1 --line 2 --quote "Baseline 100 ms" --challenge units --rationale timing --verdict supported'
    run(cmd, "Withdraw answered")
    critique["contrary"]["quote"] = "wrong"
    submit(root, run, rec, "Quote")
    critique["contrary"]["quote"] = "Baseline 100 ms"
    critique["outcome"] = "uncertain"
    submit(root, run, rec)
    run(cmd, "uncertain")
    run('no_weakness --reason checked', 'supported claims')


def test_weighted_display():
    spec = dict(column="score", unit="%", plotted="85", tolerance="0", weight_column="n",
                aggregation="weighted_mean", missing="reject", rounding="absolute_tolerance")
    result = reconciliation.mean_check("score,n\n100,1\n80,3\n", spec)
    assert result["matches"] and result["weight_sum"] == "4"
    for bad in ("100,0", "100,-2", "100,", ",1"):
        with pytest.raises(ValueError):
            reconciliation.mean_check("score,n\n" + bad, spec)
    for wrong in (dict(missing="drop"), dict(rounding="infer"), dict(aggregation="median")):
        with pytest.raises(ValueError):
            reconciliation.mean_check("score,n\n100,1", spec | wrong)


def test_edition_metadata(session, tmp_path):
    root, run = session
    run(f"init {tmp_path}/source.md --force --allow-search")
    run('add_claim --text "Two groups" --section Intro --claim_type citation')
    run('update_claim --id C1 --status supported --reason verified')
    primary = tmp_path/"paper.txt"
    primary.write_text("10.1234/foo\nTiming study\nTwo groups.")
    registry = tmp_path/"registry.json"
    registry.write_text(json.dumps(dict(message=dict(DOI="10.1234/foo", title=["Timing study"],
                                                     author=[dict(family="Khan")]))))
    cmd = (f'literature C1 --source-file {primary} --query timing --url https://doi.org/10.1234/foo '
           '--passage "Two groups." --comparison matched --published 2025-01-02 --as-of 2025-03-01 '
           '--relation supports --standing current --doi https://doi.org/10.1234/FOO --retrieved 2026-01-10 '
           f'--crossref-file {registry} --version ')
    run(cmd+'v1 --authors Wrong')
    assert "author metadata mismatch" in run("audit")
    assert not json.loads(run("citations"))["editions"][0]["entries"][0]["eligible"]
    run(cmd+'v2 --authors Khan')
    inventory = json.loads(run("citations"))
    assert len(inventory["editions"]) == 2
    assert inventory["editions"][1]["entries"][0]["eligible"]


def test_split_merge_revision_lineage(session, tmp_path):
    root, run, rec = strict(session, tmp_path)
    (root/"prior.json").write_text(json.dumps({"a":"resolved", "b":"open", "c":"open"}))
    rec["prior_status"] = "prior.json"
    rec["contract"]["objections"] = ["first", "second"]
    rec["replies"] = [
        dict(objection="first", prior_ids=["a","b"], response="Corrected", line=2, quote="Baseline 100 ms",
             status="changed", outcome="resolved"),
        dict(objection="second", prior_ids=["a"], response="Pending", pending="No new test",
             status="open", outcome="open")]
    submit(root, run, rec)
    result = cli.load_log(root).audit["dossiers"]["C1"]["comparisons"]
    assert result["lineage"]["a"]["regression"] and result["lineage"]["a"]["outcome"] == "partial"
    assert result["lineage"]["b"]["outcome"] == "resolved" and result["unmatched_prior"] == ["c"]
    rec["replies"][0]["prior_ids"] = ["unknown"]
    submit(root, run, rec, "prior objection IDs")


def test_no_invented_weakness_and_host_binding(session, tmp_path):
    root, run = session
    run(f"init {tmp_path}/source.md --contracts --force")
    run("read 1 5")
    run('add_claim --text "The baseline is 100 ms" --section Results --claim_type method')
    run('update_claim --id C1 --status supported --reason "Baseline explicitly reported"')
    submit(root, run, dict(types=["measurement"], contract=dict(sections=["results"], clauses=[], runs=[], objections=[]),
                          sections=[dict(section="results", line=2, quote="Baseline 100 ms", relation="supports")],
                          alternatives=[dict(explanation="different baseline",test="check workload")]))
    run('outline --section summary --content "Timing study"')
    run('outline --section strengths --content "The baseline timing is explicit" --claims C1')
    run('verify S1 C1 --line 2 --quote "Baseline 100 ms" --challenge units --rationale matched --verdict supported')
    run('step --target C1 --why baseline --action compare --found matched')
    run('no_weakness --reason "Only the reporting of baseline timing was assessed"')
    plan = json.loads(run("host_plan --budget 0"))
    assert "no_weakness" in plan["tasks"]["synthesis"]["input"]
    packet = dict(budget=0, plan=plan["plan"], host="fixture", confidential=False,
                  answers={k:dict(status="supported",finding="Baseline timing is explicit") for k in plan["tasks"]})
    packet["answers"]["extract/1"]["spans"]=[dict(line=2,quote="Baseline 100 ms",disposition="claim",claim="C1")]
    (root/"response.json").write_text(json.dumps(packet))
    run(f'host_review --answers {root}/response.json')
    run('decision --abstain --confidence low --reason "Limited scope"')
    from contract_proof import check_timing_report
    check_timing_report(root,run)
    assert "No substantiated weakness" in run("finalize")
    run('no_weakness --reason "Revised coverage"')
    run('export', 'Stale host review')


def test_dispute_follows_renumbered_point_and_host_reuse_fails(session):
    root, run = session
    outline(run)
    run('outline --section weaknesses --content "The baseline ratio needs checking" --claims C1')
    verify(run)
    run('verify W2 C1 --line 2 --quote "Baseline 100 ms" --challenge timing --rationale measured --verdict supported')
    plan = json.loads(run("host_plan --budget 2"))
    answers = {k:dict(status="supported",finding="Checked the table") for k in plan["tasks"]}
    answers["challenge/W2/C1"]["status"] = "uncertain"
    path = root/"a.json"
    path.write_text(json.dumps(dict(host="first",plan=plan["plan"],budget=2,answers=answers)))
    run(f"host_review --answers {path}")
    run("remove W1")
    after = json.loads(run("host_plan --budget 2"))
    assert after["pinned"] == ["challenge/W1/C1"]
    assert "S1/N1" in after["reusable"]
    assert after["plan"] != plan["plan"]
    path.write_text(json.dumps(dict(host="second",plan=after["plan"],budget=2,
                                    reuse=after["reusable"],answers={})))
    run(f"host_review --answers {path}", "same host")
    retry = {k: dict(status="supported", finding="Repeated") for k in after["pending"]}
    path.write_text(json.dumps(dict(host="first", plan=after["plan"], budget=2,
                                    reuse=after["reusable"], answers=retry)))
    run(f"host_review --answers {path}", "requires new evidence")
    run("host_plan --budget 0", "at least 1")


def test_private_replacement_and_interrupted_input(session, tmp_path, monkeypatch):
    root, run = session
    cmd = f"init {tmp_path}/source.md --force --confidential --contracts"
    run(cmd)
    before = (root/"review_log.json").read_bytes()
    marker = "SYNTHETIC-PRIVATE-INTERRUPTION"
    monkeypatch.setattr(sys, "stdin", io.StringIO('["add_note","--text","' + marker))
    assert marker not in run("private", "Private write rejected")
    assert before == (root/"review_log.json").read_bytes()
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(["add_note","--text",marker,"--section","Methods"])))
    assert marker not in run("private")
    (root/"pages").mkdir()
    (root/"pages/panel-1.png").write_bytes(b"mock")
    assert json.loads(run("retention"))["crops"] == 1
    assert marker not in run(cmd)
    assert json.loads(run("retention"))["previous"] == 2
    assert marker not in (root/"review_log.json").read_text()
    assert any(marker in file.read_text() for file in tmp_path.glob("review.previous-*/session/review_log.json"))
