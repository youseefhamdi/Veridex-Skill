"""Offline CLI regression and synthetic scientific challenge cases."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import shlex
import sys
from unittest.mock import patch

import pymupdf
import pytest

SKILL = Path(__file__).resolve().parents[1] / "veridex"
sys.path.insert(0, str(SKILL))
import review_cli as cli

PAPER = """Two samples were tested.
Baseline 100 ms, proposed 80 ms.
The abstract claims a 2x speedup.
The font is serif.
Accuracy fell from 92 to 89.
"""


@pytest.fixture
def session(tmp_path):
    paper = tmp_path / "source.md"
    paper.write_text(PAPER)
    root = tmp_path / "review"

    def command(command, error=None):
        out = StringIO()
        with patch.object(sys, "argv", ["review_cli.py", "--dir", str(root), *shlex.split(command)]), \
                redirect_stdout(out), redirect_stderr(out):
            if error:
                with pytest.raises(SystemExit) as exc:
                    cli.main()
                assert exc.value.code != 0 and error in out.getvalue(), out.getvalue()
            else:
                cli.main()
        return out.getvalue()

    command(f"init {paper}")
    return root, command


def outline(run):
    run('read 1 5')
    run('add_claim --text "The speedup is 2x" --section Abstract --claim_type empirical')
    run('update_claim --id C1 --status invalid --reason "Baseline 100 ms, proposed 80 ms"')
    run('add_note --text "Baseline timing reported" --section Results')
    run('outline --section summary --content "Timing study"')
    run('outline --section strengths --content "Baseline timing is reported" --notes N1')
    run('outline --section weaknesses --content "Speedup overstated relative to baseline" --claims C1')
    run('outline --section overall_score --content 4')
    run('step --target C1 --why Speedup --action Recompute --found Overstatement')
    assert "1.25" in run('math C1 --operation ratio --values 100 80 --finding "Same units"')


def verify(run):
    for pair in ['S1 N1', 'W1 C1']:
        run(f'verify {pair} --line 2 --quote "Baseline 100 ms, proposed 80 ms" '
            '--challenge "Checked throughput versus latency" --rationale "Timing gives 1.25x" --verdict supported')
    run('decision --confidence medium --reason "Primary speedup overstated"')



def submit(root,run,data,error=None):
    (root/"record.json").write_text(json.dumps(data))
    return run(f"dossier C1 --record {root}/record.json",error)


@pytest.mark.parametrize("command", ["export", "finalize", "export --no-evidence"])
def test_incomplete(session, command):
    root, run = session
    run(command, "Summary")
    assert not (root / "review.md").exists()
    outline(run)
    run(command, "Verify W1/C1")
    verify(run)
    run('add_claim --text "New claim" --section Intro --claim_type scope')
    run('add_question --text "Which baseline?" --section Intro')
    run(command, "Unverified C2")
    run(command, "Unresolved Q1")
    assert not (root / "review.md").exists()


def test_export_and_revisions(session):
    root, run = session
    outline(run)
    verify(run)
    assert "Ready for export" in run("audit")
    assert "1.25" in run("finalize")
    run('export --output other.md')
    assert (root/'other.md').read_bytes() == (root/'review.md').read_bytes()
    run('update_claim --id C1 --status weak --reason "Another baseline"')
    run('export', 'Verify W1/C1')
    run('set_conference icml')
    assert cli.load_log(root).review_outline.overall_score is None
    verify_without_score = 'decision --confidence low --reason "Missing timing controls"'
    run(verify_without_score, "Set overall_score")
    run('verify W1 C1 --line 2 --quote "Baseline 100 ms" --challenge "Checked controls" --rationale "Baseline mismatch" --verdict supported')
    run(verify_without_score + ' --abstain')
    assert "Abstained" in run("finalize")
    (root/'paper.md').write_text('Changed')
    run('export', 'changed source')


def test_false_support_and_duplicates(session):
    root, run = session
    run('add_question --text "Where?" --section Intro --related_claims C99', 'Hallucinated')
    run('add_note --text "The font is serif" --section Intro')
    run('add_note --text "the  FONT is serif" --section Intro', 'Duplicate')
    run('outline --section strengths --content "Large multicenter trial" --notes N1')
    run('outline --section strengths --content "Large multicenter trial" --notes N1', 'Duplicate')
    cmd = 'verify S1 N1 --challenge "Checked sample size" --rationale "Formatting" --verdict supported '
    run(cmd + '--line 4 --quote "The font is serif."', 'No shared')
    run(cmd + '--line 1 --quote "Large multicenter trial"', 'does not match')
    run('remove S1')
    assert not cli.load_log(root).review_outline.strengths


def test_force_isolation(session, tmp_path):
    root, run = session
    outline(run)
    verify(run)
    run('finalize')
    run('export --output custom.md')
    new = tmp_path / "new.tex"
    new.write_text(r"\input{part} \include{part} % \input{other}")
    (tmp_path / "part.tex").write_text(r"Repeated \input{new}")
    run(f'init {new} --force')
    assert {f.name for f in root.iterdir()} == {"review_log.json", "paper.md"}
    assert (root/"paper.md").read_text().count("Repeated") == 2
    assert list(tmp_path.glob("review.previous-*/session/custom.md"))
    run('finalize', 'Summary')
    assert not (root/'steps.md').exists()


def test_visual_coverage(session, tmp_path):
    root, run = session
    pdf = tmp_path / "paper.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50, 70), PAPER)
        doc.new_page().draw_line((50, 70), (250, 70))
        doc.save(pdf)
    run(f'init {tmp_path}/source.md --pdf {pdf} --force')
    assert not list((root / "pages").glob("*.png"))
    outline(run)
    verify(run)
    run("finalize", "Inspect page 2")
    run('visual 1 --status clear --finding "Baseline timing 100 ms versus 80 ms"')
    run('visual 2 --status unclear --finding "Unlabelled line"')
    run("export", "Inspect page 2")
    run('visual 2 --status issue --finding "Horizontal line lacks a label"')
    run('verify S1 N1 --page 1 --region "upper left" --rationale "Visible timing" --challenge "Checked units" --verdict supported')
    run('decision --confidence low --reason "Figure lacks labels"')
    assert "Horizontal line" in run("finalize")
    (root / "pages/0002.png").write_bytes(b"changed")
    run("finalize", "Page 2 changed")


def test_novelty_and_math(session):
    root, run = session
    run('add_claim --text "First of its kind" --section Intro --claim_type novelty')
    run('update_claim --id C1 --status supported --reason "Authors assert priority"')
    run('literature C1 --comparison "No access"')
    assert "Check prior work" in run("audit")
    run('literature C1 --url https://example.org --comparison "Earlier work"', 'disabled')
    assert "-3" in run('math C1 --operation difference --values 89 92 --finding "Percentage points"')
    run('math C1 --operation ratio --values 89 0 --finding "Invalid denominator"', 'Invalid numeric')


def test_revision_archives_stale_files(session):
    root, run = session
    outline(run)
    verify(run)
    run("finalize")
    run("export --output custom.md")
    run("read 1 2")
    assert "Ready for export" in run("audit")
    run("set_conference icml")
    for name in ("review.md", "custom.md"):
        assert not (root / name).exists()
        assert list(root.glob(f".superseded-*/{name}"))


def test_scope_despite_shared_vocabulary(session):
    root, run = session
    run('add_note --text "Baseline and proposed timings use identical units" --section Results')
    run('outline --section strengths --content "Baseline validated in a large multicenter trial" --notes N1')
    run('verify S1 N1 --line 2 --quote "Baseline 100 ms, proposed 80 ms." '
        '--rationale "Timing" --challenge "Compared values" --verdict supported', 'Scope assertion')


def test_optional_second_pass(session, tmp_path):
    from second_pass import inspect
    from unittest.mock import Mock
    from types import SimpleNamespace
    root, run = session
    run("second_pass", "--allow-upload")
    pdf = tmp_path / "rendered.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 60), PAPER)
        doc.new_page().insert_text((40, 60), "Appendix")
        doc.save(pdf)
    run(f'init {tmp_path}/source.md --pdf {pdf} --force')
    outline(run)
    run('visual 1 --status clear --finding "Baseline timing 100 ms"')
    run('visual 2 --status clear --finding "Appendix title"')
    verify(run)
    log = cli.load_log(root)
    client = Mock()
    def response(status):
        body = json.dumps(dict(status=status, finding="Measured baseline"))
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=body))])
    create = client.chat.completions.create
    create.side_effect = [response(x) for x in ("clear", "clear", "supported", "unsupported")]
    for _ in range(2):
        inspect(log, root, client, lambda: cli.save_log(log, root))
    assert create.call_count == 4
    for call in create.call_args_list[:2]:
        assert call.kwargs["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
        assert call.kwargs["store"] is False
    run("finalize", "Second pass unresolved for W1/C1")


def test_real_pdf_all_pages(session, tmp_path, monkeypatch):
    root, run = session
    pdf = tmp_path / "paper.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 60), "Results and tables")
        doc.new_page().draw_rect((40, 60, 220, 180))
        doc.new_page().insert_text((40, 60), "Appendix proof")
        doc.save(pdf)
    monkeypatch.setitem(sys.modules, "pymupdf4llm", None)
    run(f"init {pdf} --force")
    assert "Appendix proof" in (root / "paper.md").read_text()
    assert all(f"Inspect page {n}" in run("audit") for n in [1, 2, 3])
    assert len(set(cli.load_log(root).audit["pages"].values())) == 3


def test_external_literature_records(session, tmp_path):
    root, run = session
    run(f'init {tmp_path}/source.md --force --allow-search')
    run('add_claim --text "New benchmark" --claim_type novelty --section Intro')
    run('update_claim --id C1 --status weak --reason "Related benchmark uses different data"')
    run('literature C1 --url https://example.org/prior --query "benchmark" '
        '--passage "Section 3 uses another split" --comparison "Earlier paper uses a different split"')
    assert "Check prior work" not in run("audit")
    assert cli.load_log(root).audit["literature"]["C1"][0]["query"] == "benchmark"


def journal_checks(run):
    run('journal_check fit --points S1 --finding "Latency under a fixed workload is relevant to systems."')
    run('journal_check contribution --points W1 --finding "The speedup claim overstates the contribution."')
    run('journal_check validation --points S1 W1 --finding "The baseline supports recomputation."')


@pytest.mark.parametrize("name,key", [
    ("IEEE TDSC", "tdsc"), ("TIFS", "tifs"), ("TKDE", "tkde"), ("TPAMI", "tpami"),
    ("TSE", "tse"), ("IEEE Access", "access"), ("ESWA", "eswa"), ("C&S", "cs"),
    ("JISA", "jisa"), ("KBS", "kbs"), ("Information Sciences", "ins"), ("ACM TOPS", "tops"),
    ("TOSEM", "tosem"), ("ACM Computing Surveys", "csur"),
])
def test_journal_profiles(session, tmp_path, name, key):
    root, run = session
    profile = cli.journals.JOURNALS[key]
    assert profile["name"] in run(f'journals "{name}"')
    assert cli.journals.journal_id(profile["name"]) == key
    run(f'init {tmp_path}/source.md --force --journal "{name}"')
    assert cli.load_log(root).conference == key
    run('outline --section overall_score --content 4', "Journal reviews")
    assert "journal_check fit" in run("audit")
    assert profile["fit"] in run("show")


def test_journal_end_to_end(session):
    root, run = session
    outline(run)
    verify(run)
    run("finalize")
    run("set_journal TDSC")
    assert not (root / "review.md").exists()
    assert cli.load_log(root).review_outline.overall_score is None
    run('journal_check fit --points S99 --finding "Scope"', "existing outline")
    run('decision --recommendation major --confidence high --reason "Incorrect latency"', "--revision")
    run('decision --recommendation reject --confidence high --reason "Incorrect latency"')
    run("finalize", "journal_check validation")
    journal_checks(run)
    run('decision --recommendation major --confidence high --reason "Incorrect latency" '
        '--revision "Recompute speedup and report confidence intervals."')
    output = run("finalize")
    assert "Major revision" in output and "Recompute speedup" in output
    assert "IEEE Transactions on Dependable and Secure Computing" in output
    assert "Overall Score" not in output
    assert 'id="point-W1"' in output and "[W1](#point-W1)" in output
    run('set_journal "IEEE TDSC"')
    assert "Ready for export" in run("audit")
    run('set_journal "C&S"')
    assert not (root / "review.md").exists()
    assert not cli.load_log(root).audit.get("journal")
    run('export', 'journal_check fit')
    journal_checks(run)
    run('decision --abstain --confidence low --reason "Unclear practical applicability"')
    assert "Abstained" in run("finalize --no-evidence")
    run("set_conference icml")
    run("finalize", "Set a score")
    run('decision --recommendation accept --reason evidence --confidence high', 'journal session')


def test_journal_decision_rules(session):
    root, run = session
    run("set_journal access")
    run('decision --recommendation minor --confidence low --reason edits --revision rewrite', 'accept, reject')
    run('decision --recommendation accept --confidence high --reason evidence --abstain', "Abstention")
    run('set_journal unknown', "Unknown journal")
    assert cli.load_log(root).conference == "access"


def test_journal_citations_stale(session):
    root, run = session
    outline(run)
    run("set_journal eswa")
    run('journal_check fit --points S1 --finding unclear', "Verify S1/N1")
    for pair in ("S1 N1", "W1 C1"):
        run(f'verify {pair} --line 2 --quote "Baseline 100 ms" --rationale timing '
            '--challenge "Compared units" --verdict supported')
    journal_checks(run)
    run('verify S1 N1 --line 2 --quote "Baseline 100 ms" --rationale updated '
        '--challenge "Recalculated" --verdict supported')
    assert "journal_check fit" in run("audit")


def test_source_chronology_and_disagreement(session, tmp_path):
    root, run = session
    prior = tmp_path / "prior.txt"
    prior.write_text("Earlier article\nTested on two\nseparate datasets.")
    run(f"init {tmp_path}/source.md --allow-search --force")
    run('add_claim --text "The reference tested two datasets" --section Intro --claim_type citation')
    run('update_claim --id C1 --status supported --reason "Examined cited study"')
    base = ('literature C1 --url https://example.org/sample --query datasets --comparison "Two sets" '
            f'--source-file {prior} --passage "Tested on two separate datasets." --as-of 2026-09-01 ')
    run(base.replace("two separate", "ten separate") +
        '--standing current --published 2025-02-10 --relation supports', 'Passage not found')
    run(base + '--standing current --published 2026-10-01 --relation supports')
    run(base + '--standing retracted --published 2026-01-01 --relation supports')
    assert "Check prior work" in run("audit")
    run(base + '--standing current --published 2026-01-01 --relation supports')
    assert "Check prior work" not in run("audit")
    assert cli.load_log(root).audit["literature"]["C1"][-1]["locations"] == ["line 2"]
    run(base + '--standing current --published 2026-01-01 --relation contradicts')
    assert "Conflicting sources" in run("audit")
    run(base.replace("2026-09-01", "2026-09-02") +
        '--standing current --published 2026-01-01 --relation context', "same manuscript cutoff")


def test_blinded_visual_request(session, tmp_path):
    from second_pass import inspect
    from unittest.mock import Mock
    from types import SimpleNamespace
    root, run = session
    pdf = tmp_path / "test.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((30, 40), "Fig. 3: Baseline 100 ms")
        doc.save(pdf)
    run(f'init {tmp_path}/source.md --pdf {pdf} --force')
    outline(run)
    run('visual 1 --status clear --finding "PRIVATE-OPINION baseline timing"')
    run('verify S1 N1 --line 2 --quote "Baseline 100 ms" --page 1 --region "upper left" '
        '--challenge "PRIVATE-CHALLENGE" --rationale "PRIVATE-REASON" --verdict supported')
    log = cli.load_log(root)
    client = Mock()
    replies = [dict(status="clear", finding="Timing"), dict(status="supported", finding="Visible")]
    create = client.chat.completions.create
    create.side_effect = [SimpleNamespace(choices=[SimpleNamespace(
        finish_reason="stop", message=SimpleNamespace(content=json.dumps(row)))]) for row in replies]
    inspect(log, root, client, lambda: None)
    page, point = [c.kwargs["messages"][1]["content"] for c in create.call_args_list]
    assert json.loads(page[0]["text"])["inspect"] == ["Figure 3"]
    assert "PRIVATE-" not in point[0]["text"]
    payload = json.loads(point[0]["text"])
    assert "record" not in payload and "observation" not in payload["anchor"]
    assert "context" in payload and point[1]["type"] == "image_url"


def test_pdf_source_match_and_manual_display(session, tmp_path):
    from research_checks import match_passage
    root, run = session
    with pymupdf.open() as doc:
        doc.new_page()
        doc.new_page().insert_text((50, 60), "Table II: Proposed baseline")
        doc.save(tmp_path / "prior.pdf")
    assert match_passage(tmp_path / "prior.pdf", "Proposed baseline", {})["locations"] == ["page 2"]
    run(f'init {tmp_path}/source.md --pdf {tmp_path}/prior.pdf --force')
    assert "Table II pending" in run("visual 2")
    run('display 1 "Plate A" --add --status unclear --finding "Inspect scan"')
    assert "Check Plate A on page 1" in run("audit")


def test_counterevidence_search_does_not_mark_coverage(session):
    root, run = session
    before = (root / "review_log.json").read_bytes()
    assert "L5: Accuracy fell" in run('locate "accuracy 89" --limit 1')
    assert "No lexical match" in run("locate impossibleterm")
    run("locate test --limit 0", "between 1 and 20")
    assert (root / "review_log.json").read_bytes() == before
    assert "Unread lines: 1-5" in run("audit")


@pytest.mark.parametrize("point, problem", [
    ("Accuracy rose from 92 to 89.", "direction"),
    ("Accuracy increased by 3 points.", "direction"),
    ("Accuracy fell by 5 points.", "magnitude"),
    ("Accuracy fell from 93 to 89.", "endpoints"),
    ("Accuracy fell from 92 to 89, proving a causal effect of architecture.", "causal"),
    ("Architecture caused the accuracy decline.", "causal"),
    ("Accuracy fell by 3 points.", None),
    ("The accuracy decline does not establish a causal effect.", None),
    ("Accuracy fell, but causality remains uncertain.", None),
])
def test_verified_comparison(session, point, problem):
    _, run = session
    run('add_claim --text "Accuracy fell" --section Results --claim_type empirical')
    run('math C1 --operation difference --values 89 92 --finding "Change in points"')
    run(f'outline --section weaknesses --content "{point}" --claims C1')
    command = ('verify W1 C1 --line 5 --quote "Accuracy fell from 92 to 89." '
               '--challenge "Checked order" --rationale "Same outcome" --verdict ')
    run(command + 'supported', problem)
    if problem:
        run(command + 'uncertain')


def test_changed_calculation_requires_new_verification(session):
    _, run = session
    outline(run)
    verify(run)
    run('math C1 --operation ratio --values 80 100 --finding "Inverse ratio"')
    assert "Verify W1/C1" in run("audit")


def test_reversed_difference_operands(session):
    _, run = session
    run('add_claim --text "Accuracy fell" --section Results --claim_type empirical')
    run('math C1 --operation difference --values 92 89 --finding "Change in points"')
    run('outline --section weaknesses --content "Accuracy fell by 3 points" --claims C1')
    run('verify W1 C1 --line 5 --quote "Accuracy fell from 92 to 89." '
        '--challenge order --rationale units --verdict supported', 'operands')


def test_extended_and_arabic_labels():
    from research_checks import candidates
    assert list(candidates("الشكل ١. ملخص\nExtended Data Fig. 3. Panel\nFig. 3. Main\nالجدول ٢: النتائج")) == [
        "Figure 1", "Extended Data Figure 3", "Figure 3", "Table 2"]


def test_search_fallback_and_exact_priority():
    from research_checks import locate
    lines = ["Holdout hyperparameters", "", "", "Validation tuning"]
    assert locate(lines[:1], "validation tuning", 1) == [(1, 1, 1)]
    assert locate(lines, "validation tuning", 1)[0][2] == 4


def test_premise_coverage_and_challenge(session):
    root, run = session
    outline(run)
    verify(run)
    run('add_note --text "Accuracy fell" --section Results')
    run('outline --section weaknesses --content "Baseline timing is reported; Accuracy fell by 3 points" --notes N1,N2')
    common = ' --challenge "Checked discussion" --rationale "Matched values" --verdict supported'
    first = 'verify W2 N1 --premise 1 --line 2 --quote "Baseline 100 ms"' + common
    run(first + ' --counter-line 3 --counter-quote "No speedup"', "Quote does not match")
    run(first + ' --counter-line 3 --counter-quote "The abstract claims a 2x speedup."')
    second = 'verify W2 N2 --line 5 --quote "Accuracy fell from 92 to 89." ' + common
    run(second, "Select a premise")
    run(second + ' --premise 3', "Invalid premise")
    run(second + ' --premise 1', "shared evidence")
    assert "W2 premise 2" in run("audit")
    run(second + ' --premise 2')
    run('decision --confidence high --reason "Matched comparisons"')
    run('finalize')
    review = (root / "review.md").read_text()
    assert "W2/N2" in review and "Premise 2" in review and "Counterevidence L3" in review


@pytest.mark.parametrize("point,source,problem", [
    ("Accuracy rose from 80% to 90%.", "Accuracy rose from 80% to 90%.", None),
    ("Accuracy rose by three percentage points.", "Accuracy fell from 92% to 89%.", "direction"),
    ("Accuracy fell by two points.", "Accuracy fell from 92% to 89%.", "magnitude"),
    ("Latency fell by three points.", "Latency fell from 92 ms to 89 ms.", "units"),
    ("Accuracy rose by 10%.", "Accuracy rose from 80% to 90%.", "magnitude"),
    ("Accuracy rose by 12.5%.", "Accuracy rose from 80% to 90%.", None),
    ("Latency decreased from 100 ms to 80 ms.", "Latency decreased from 100 ms to 80 ms.", None),
    ("Latency increased from 100 ms to 80 ms.", "Latency decreased from 100 ms to 80 ms.", "direction"),
    ("Cost rose from 1 to 2, as expected.", "Cost fell from 2 to 1, as expected.", "endpoints"),
    ("Accuracy rose from 80% to 90%.", "Accuracy rose from 80 to 90.", "units"),
    ("Accuracy rose by 5 points.", "Accuracy was reported.", "source"),
    ("Training caused the gain.", "Training never caused the gain.", "causal"),
    ("Training caused the gain.", "Training caused the gain.", None),
])
def test_comparison_controls(point, source, problem):
    from research_checks import check_assertions
    if problem:
        with pytest.raises(ValueError, match=problem):
            check_assertions(point, source, {})
    else:
        check_assertions(point, source, {})


def test_structured_calculation_and_legacy_binding(session):
    from audit import fingerprint, points, records
    root, run = session
    outline(run)
    verify(run)
    log = cli.load_log(root)
    row = log.audit["math"]["C1"]
    assert (row["operation"], row["values"], row["result"]) == ("ratio", ["100", "80"], "1.25")
    log.audit["checks"]["W1/C1"]["binding"] = fingerprint([
        dict(points(log))["W1"].model_dump(), records(log)["C1"].model_dump()])
    cli.save_log(log, root)
    run("export", "Verify W1/C1")


def test_panel_crop_blind_context(session, tmp_path):
    from second_pass import inspect, page_binding
    from unittest.mock import Mock
    import base64
    root, run = session
    pdf = tmp_path / "panel.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((30, 60), "Figure 3. Baseline latency")
        doc.save(pdf)
    run(f'init {tmp_path}/source.md --pdf {pdf} --force')
    cmd = ('display 1 "Figure 3" --status conflict --finding "PRIVATE timing discrepancy" '
           '--claim-line 3 --claim-quote "The abstract claims a 2x speedup." --box ')
    run(cmd + "0 0 5000 100", "bounds")
    run(cmd.replace("2x", "3x") + "10 20 400 200", "Quote does not match")
    run(cmd + "10 20 400 200")
    log = cli.load_log(root)
    before = page_binding(log.audit, "1")
    client = Mock()
    create = client.chat.completions.create
    choice = Mock()
    create.return_value.choices = [choice]
    choice.finish_reason = "stop"
    choice.message.content = '{"status":"issue","finding":"Check scale"}'
    inspect(log, root, client, lambda: None)
    parts = create.call_args.kwargs["messages"][1]["content"]
    assert "PRIVATE" not in parts[0]["text"] and "2x speedup" in parts[0]["text"]
    assert len(parts) == 3
    crop = pymupdf.Pixmap(base64.b64decode(parts[2]["image_url"]["url"].split(",")[1]))
    assert (crop.width, crop.height) == (390, 180)
    run(cmd + "11 20 400 200")
    updated = page_binding(cli.load_log(root).audit, "1")
    assert updated != before
    run('display 1 "Figure 3" --status match --finding "Corrected reviewer interpretation"')
    assert page_binding(cli.load_log(root).audit, "1") == updated


def test_doi_receipt_and_stale_source(session, tmp_path):
    root, run = session
    prior = tmp_path / "article.txt"
    prior.write_text("doi:10.1234/paper.2\nTwo datasets.")
    run(f"init {tmp_path}/source.md --force --allow-search")
    run('add_claim --text "Two datasets" --section Intro --claim_type citation')
    run('update_claim --id C1 --status supported --reason "Matched article"')
    cmd = (f'literature C1 --source-file {prior} --query datasets --url https://doi.org/10.1234/paper.2 '
           '--passage "Two datasets." --comparison "Matched" --published 2025-01-02 --as-of 2025-03-01 '
           '--relation supports --standing current --doi 10.1234/paper.2 --version v2 --retrieved 2026-01-10')
    run(cmd.replace("paper.2", "paper.3"), "DOI")
    run(cmd.replace("2026-01-10", "2024-12-01"), "retrieval")
    run(cmd)
    assert "Check prior work" not in run("audit")
    prior.write_text("Updated content")
    assert "changed or missing" in run("audit")
    prior.write_text("doi:10.1234/paper.2\nTwo datasets.")
    run(cmd.replace("current", "retracted").replace("01-10", "01-11"))
    run(cmd, "newer receipt")
    assert "Check prior work" in run("audit")


def test_proportionate_revision(session):
    _, run = session
    outline(run)
    verify(run)
    run("set_journal TDSC")
    journal_checks(run)
    cmd = ('decision --confidence high --recommendation major --reason "Central claim" '
           '--revision "Recompute speedup" --weakness W1 --acceptance "Ratio equals 1.25" ')
    run(cmd.replace("W1", "S1"), "verified weakness")
    run(cmd + "--effort experiment", "alternative")
    run(cmd + '--effort experiment --alternative "Raw timings are missing for other workloads" '
        '--optional "Release the plotting script"')
    output = run('finalize')
    assert "Ratio equals 1.25" in output and "Optional" in output and "Raw timings" in output


def test_adaptive_plan_cache_and_disagreement(session):
    from second_pass import inspect
    from unittest.mock import Mock
    from types import SimpleNamespace
    root, run = session
    outline(run)
    verify(run)
    before = (root / "review_log.json").read_bytes()
    plan = json.loads(run("verification_plan --adaptive"))
    assert plan["requests"] == 3 and plan["challenge"] == ["W1/C1"]
    assert (root / "review_log.json").read_bytes() == before
    log = cli.load_log(root)
    client = Mock()
    create = client.chat.completions.create
    def response(status):
        message = SimpleNamespace(content=json.dumps(dict(status=status, finding="private first assessment")))
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=message)])
    create.side_effect = [response("supported"), response("supported"), response("unsupported")]
    save = lambda: cli.save_log(log, root)
    inspect(log, root, client, save, adaptive=True)
    assert create.call_count == 3
    assert "private first assessment" not in str(create.call_args.kwargs)
    assert "challenge" in create.call_args.kwargs["messages"][0]["content"].lower()
    assert "challenge unresolved for W1/C1" in run("audit")
    inspect(log, root, client, save)
    assert create.call_count == 3
    assert json.loads(run("verification_plan"))["requests"] == 0
    run('verify S1 N1 --line 2 --quote "Baseline 100 ms, proposed 80 ms" '
        '--challenge "Reworded private note" --rationale "Same units" --verdict supported')
    assert json.loads(run("verification_plan"))["requests"] == 0
    run('verify S1 N1 --line 2 --quote "Baseline 100 ms" '
        '--challenge "Checked again" --rationale "Timing" --verdict supported')
    assert json.loads(run("verification_plan"))["requests"] == 1


def test_crossref_receipt_and_notice(session, tmp_path):
    root, run = session
    primary = tmp_path / "article.txt"
    primary.write_text("10.1234/foo\nStudy of timing\nTwo groups.")
    run(f"init {tmp_path}/source.md --force --allow-search")
    run('add_claim --text "Two groups" --section Intro --claim_type citation')
    run('update_claim --id C1 --status supported --reason "Read article"')
    cmd = (f'literature C1 --source-file {primary} --query timing --url https://doi.org/10.1234/foo '
           '--passage "Two groups." --comparison matched --published 2025-01-02 --as-of 2025-03-01 '
           '--relation supports --standing current --doi 10.1234/foo --version v2 --retrieved 2026-01-10')
    metadata = tmp_path / "record.json"
    msg = {"DOI": "10.1234/foo", "title": ["Study of timing"], "published": {"date-parts": [[2025, 1, 2]]}}
    metadata.write_text(json.dumps({"message": dict(msg, DOI="10.1234/other")}))
    run(cmd + f" --crossref-file {metadata}", "DOI mismatch")
    metadata.write_text(json.dumps({"message": msg}))
    run(cmd + f" --crossref-file {metadata}")
    assert "Check prior work" not in run("audit")
    msg["updated-by"] = [{"type": "retraction", "DOI": "10.1234/notice"}]
    with patch("research_checks.urlopen") as fetch:
        fetch.return_value.__enter__.return_value.read.return_value = json.dumps({"message": msg}).encode()
        run(cmd + " --crossref")
        assert fetch.call_args.args[0].full_url == "https://api.crossref.org/works/10.1234%2Ffoo"
    assert "retraction" in run("audit")
    assert "Check prior work" in run("audit")


def test_crossref_privacy_and_shared_retraction(session, tmp_path):
    root, run = session
    article = tmp_path / "source2.txt"
    article.write_text("10.1234/test\nActual title\nTwo groups.")
    metadata = tmp_path / "crossref.json"
    cmd = (f'literature C1 --source-file {article} --query timing --url https://doi.org/10.1234/test '
           '--passage "Two groups." --comparison matched --published 2025-01-02 --as-of 2025-03-01 '
           '--relation supports --standing current --doi 10.1234/test --version v1 --retrieved 2026-01-10')
    add = 'add_claim --text "Two groups" --section Intro --claim_type citation'
    run(add)
    with patch("research_checks.urlopen") as network:
        run(cmd + " --crossref", "External search disabled")
        network.assert_not_called()
    run(f"init {tmp_path}/source.md --force --allow-search")
    for key in ("C1", "C2"):
        run(add if key == "C1" else add.replace("Two groups", "Comparison between distinct cohorts"))
        run(f'update_claim --id {key} --status supported --reason "Read both groups"')
        run(cmd.replace("C1", key))
    msg = {"DOI": "10.1234/test", "title": ["Wrong work"]}
    metadata.write_text(json.dumps({"message": msg}))
    run(cmd + f" --crossref-file {metadata}", "title mismatch")
    msg.update(title=["Actual title"])
    msg["updated-by"] = [{"type": "retraction", "DOI": "10.1234/notice"}]
    metadata.write_text(json.dumps({"message": msg}))
    run(cmd + f" --crossref-file {metadata}")
    assert "Check prior work for C2" in run("audit")
    run(cmd.replace("C1", "C2"))
    assert "Check prior work for C2" in run("audit")


def test_same_inputs_reuse_distinct_assertions_do_not(session):
    from second_pass import inspect
    from unittest.mock import Mock
    root, run = session
    outline(run)
    verify(run)
    run('add_note --text "Baseline timing is reported" --section Results')
    run('outline --section strengths --content "Baseline latency uses milliseconds" --notes N1,N2')
    for ref in ("N1", "N2"):
        run(f'verify S2 {ref} --line 2 --quote "Baseline 100 ms, proposed 80 ms" '
            '--challenge "Compared units" --rationale "Timing" --verdict supported')
    assert json.loads(run("verification_plan"))["requests"] == 3
    log = cli.load_log(root)
    client = Mock()
    choice = Mock()
    choice.finish_reason = "stop"
    choice.message.content = '{"status":"supported","finding":"Timing in ms"}'
    client.chat.completions.create.return_value.model = "test"
    client.chat.completions.create.return_value.choices = [choice]
    summary = inspect(log, root, client, lambda: cli.save_log(log, root))
    assert summary["reused"] == 1 and client.chat.completions.create.call_count == 3
    assert len(log.audit["second_pass"]) == 4
    assert run("audit").count("Second pass unresolved") == 0


@pytest.mark.parametrize("route", ["finalize", "export", "export --no-evidence", "finalize --no-evidence"])
def test_arithmetic_export_guard(session, route):
    root, run = session
    outline(run)
    verify(run)
    for claim in ["100 ms divided by 80 ms gives a 3x speedup.", "The speedup is 3×.",
                  "Baseline 100 ms, proposed 80 ms, resulting in a 3× speedup."]:
        run(f'outline --section summary --content "{claim}"')
        run('decision --confidence medium --reason "Timings checked"')
        run(route, "Arithmetic mismatch")
        assert not (root / "review.md").exists()
    run('outline --section summary --content "The claimed 2x speedup is overstated. 100 ms / 80 ms = 1.25×."')
    run('decision --confidence medium --reason "Timing gives 1.25x"')
    run(route)
    assert (root / "review.md").exists()


@pytest.mark.parametrize("sentence,invalid", [
    ("100 ÷ 80 = 3", True), ("100 / 0 = 4", True), ("0.1 s / 80 ms = 1.25", False),
    ("90 - 70 = 19", True), ("5 × 6 = 30", False), ("1 / 3 = 0.33", False),
    ("0.1 + 0.2 = 0.3", False), ("From 80% to 90%, a 10 percentage point increase.", False),
    ("From 80% to 90%, a 10% increase.", True), ("From 80% to 90%, a 12.5% increase.", False),
    ("From 90 to 81, a 10% increase.", True), ("From 90 to 81, a 10% decrease.", False),
    ("Baseline 1 s, proposed 250 ms, a 4× speedup.", False),
    ("Baseline 1 s, proposed 250 ms, a 5× speedup.", True),
])
def test_prose_calculations(sentence, invalid):
    import arithmetic
    assert bool(list(arithmetic.problems(sentence))) == invalid


def test_lazy_render_bound_and_pdf_integrity(session, tmp_path):
    root, run = session
    pdf = tmp_path/"four.pdf"
    with pymupdf.open() as doc:
        for n in range(4):
            doc.new_page().insert_text((50,70), f"Figure {n+1}. Result")
        doc.save(pdf)
    run(f"init {pdf} --force")
    assert "Inspect page 4" in run("audit")
    plan = json.loads(run("host_plan"))
    assert [t["render_page"] for t in plan["tasks"].values()] == [1,2,3,4]
    assert not (root/"pages").exists()
    for n in range(1,5):
        assert f"Figure {n} pending" in run(f"visual {n}")
        if n == 1:
            first = (root/"pages/0001.png").read_bytes()
        assert len(list((root/"pages").glob("*.png"))) <= 2
    assert not (root/"pages/0001.png").exists()
    run("visual 1")
    assert (root/"pages/0001.png").read_bytes() == first
    pdf.write_bytes(b"other")
    run("visual 1", "changed source PDF")
    run("finalize", "changed source PDF")
