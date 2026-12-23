"""Round-3 resolution tests for the new review-hardening controls."""
import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_review_skill import cli, session, outline, verify
import sys
SKILL = Path(__file__).resolve().parents[1] / "veridex"
sys.path.insert(0, str(SKILL))
import availability
import citation_fields
import dossier
import readiness
import reconciliation
import reporting
import research_checks
import review_queue
import review_scope
import science
import screening
import second_pass
import stat_verify
import unit_checks
import visual_evidence

import arithmetic
from crop_quality import assess_crop


def test_url_passage_source_persisted_and_rechecked(session, tmp_path):
    root, run = session
    prior = tmp_path / "article.txt"
    prior.write_text("doi:10.1234/pass\nTitle\nPassage text.")
    run(f"init {tmp_path}/source.md --force --allow-search")
    run('add_claim --text "Passage text" --section Intro --claim_type citation')
    run('update_claim --id C1 --status supported --reason "Matched passage"')
    cmd = (f'literature C1 --source-file {prior} --query passage --url https://doi.org/10.1234/pass '
           '--passage "Passage text." --comparison matched --published 2025-01-02 --as-of 2025-03-01 '
           '--relation supports --standing current --doi 10.1234/pass --version v1 --retrieved 2026-01-10')
    run(cmd)
    row = cli.load_log(root).audit["literature"]["C1"][0]
    assert row["source_path"] == str(prior.resolve())
    prior.write_text("doi:10.1234/pass\nTitle\nChanged passage.")
    assert "changed or missing" in run("audit")


def test_citation_fields_extended_and_datacite_offline(tmp_path):
    assert citation_fields.compare_reference(
        {"volume": "12", "issue": "3", "pages": "1309–1319",
         "article_number": "101880T", "journal": "Journal of Tests"},
        {"volume": "12", "issue": "03", "page": "1309-1319",
         "article-number": "101880T", "container-title": ["Journal of Tests"]},
    )["volume"] == "matched"
    assert citation_fields.compare_reference(
        {"authors": ["Ada Lovelace", "Grace Hopper"]},
        {"authors": ["Grace Hopper", "Ada Lovelace"]},
    )["authors"] == "conflict"

    record = tmp_path / "datacite.json"
    record.write_text(json.dumps({"data": {"id": "10.1234/dataset", "attributes": {
        "doi": "10.1234/dataset", "titles": [{"title": "A Dataset"}],
        "creators": [{"familyName": "Lovelace", "name": "Ada Lovelace"}],
        "publicationYear": 2024, "container": {"title": "Data Journal", "volume": "2",
        "issue": "1", "firstPage": "1", "lastPage": "9"},
        "types": {"resourceTypeGeneral": "Dataset"},
    }}}))
    parsed = research_checks.registry_record("10.1234/dataset", record, "datacite")
    assert parsed["provider"] == "datacite" and parsed["agency"] == "DataCite"
    assert parsed["fields"]["journal"] == ["Data Journal"] or parsed["fields"]["journal"] == "Data Journal"
    assert research_checks.provider_receipt("datacite", "resolved", "10.1234/dataset")["status"] == "resolved"
    assert research_checks.combine_provider_states([
        research_checks.provider_receipt("crossref", "unknown", "10.1/x"),
        research_checks.provider_receipt("datacite", "absent", "10.1/x"),
    ]) == "unknown"
    assert research_checks.combine_provider_states([
        research_checks.provider_receipt("crossref", "absent", "10.1/x"),
        research_checks.provider_receipt("datacite", "absent", "10.1/x"),
    ]) == "absent"


def test_registry_non_citable_and_receipt_issues(tmp_path):
    record = tmp_path / "review.json"
    record.write_text(json.dumps({"message": {
        "DOI": "10.1234/review", "title": ["Review for: A Study"],
        "type": "peer-review",
    }}))
    parsed = research_checks.registry_record("10.1234/review", record)
    assert parsed["citable"] is False
    row = dict(doi="10.1234/review", version="v1", url="https://doi.org/10.1234/review",
               retrieved="2026-01-10", sha256="a" * 64, locations=["line 1"],
               standing="current", published="2025-01-01", cutoff="2025-03-01",
               relation="supports", author_match="not_requested", registry=parsed,
               identity_resolution=research_checks.provider_receipt(
                   "crossref", "resolved", "10.1234/review", sha256=parsed["sha256"]))
    assert research_checks.eligible(row) is False
    claim = SimpleNamespace(id="C1")
    assert any("not citable" in issue for issue in research_checks.receipt_issues(claim, [row]))
    # A modified receipt digest is detected.
    row["registry"] = dict(parsed, citable=True, sha256="b" * 64)
    assert any("digest mismatch" in issue for issue in research_checks.receipt_issues(claim, [row]))


def test_offset_and_log_units_rejected():
    assert not list(arithmetic.problems("20 °C + 5 delta_°C = 25 °C"))
    assert list(arithmetic.problems("20 °C + 5 °C = 25 °C"))
    assert list(arithmetic.problems("10 dBm + 10 dBm = 20 dBm"))
    assert list(arithmetic.problems("20 °C × 2 = 40 °C"))
    assert not list(arithmetic.problems("1 m × 1 m = 1 m²"))


def test_paired_timeouts_and_completion_denominators(tmp_path):
    rec = dict(metric="accuracy", unit="%", split="test", cohort="all", run="A",
               results="runs.csv", config="config.json", partitions="split.json",
               commit="c" * 40, expected="-1", tolerance="0.001",
               reported_p="0.25", p_tolerance="0", completion_policy="complete_pairs")
    (tmp_path / "config.json").write_text('{"metric":"accuracy"}')
    (tmp_path / "split.json").write_text('{"train":["a"],"test":["b"]}')
    (tmp_path / "runs.csv").write_text(
        "seed,baseline,proposed\nA,4,3\nB,4,3\nC,4,3\nD,4,timeout\n")
    status, detail = science.paired(rec, tmp_path, {})
    assert status == "consistent"
    assert "completed baseline 4/4" in detail and "proposed 3/4" in detail
    assert "complete pairs 3/4" in detail and "timeout=1" in detail
    # Status columns are also accepted.
    (tmp_path / "runs.csv").write_text(
        "seed,baseline,proposed,baseline_status,proposed_status\n"
        "A,4,3,ok,ok\nB,4,3,ok,ok\nC,4,3,ok,ok\nD,4,,ok,timeout\n")
    status, detail = science.paired(rec, tmp_path, {})
    assert status == "consistent" and "proposed 3/4" in detail


def test_equivalence_and_observed_power_are_insufficient():
    rows = stat_verify.checks(
        "No significant difference was found (p=0.42), therefore the treatments are equivalent.")
    assert any(row["verdict"] == "insufficient" for row in rows)
    assert not stat_verify.claims("TOST with margin ±0.5, 90% CI [−0.2,0.3] shows equivalence.")
    assert not stat_verify.claims("The result was inconclusive.")
    rows = stat_verify.checks("Post-hoc power = 0.80 demonstrates adequate sensitivity.")
    assert any(row["kind"] == "power" and row["verdict"] == "insufficient" for row in rows)


def test_stat_verify_mixed_comma_grouping_supported():
    row = stat_verify.checks("1,234/2000 (61.7%)")[0]
    assert row["verdict"] == "supported"
    assert stat_verify.checks("1,234/2000 (62.7%)")[0]["verdict"] == "contradicted"


def test_reporting_guideline_selection_and_tasks():
    rct = reporting.audit("We conducted a randomized controlled trial of 120 adults. We report blinding and sample size.")
    assert rct["guideline_id"] == "consort" and "CONSORT" in rct["guideline_name"]
    assert any(item["status"] == "not_reported" for item in rct["items"])
    assert any(question.startswith("AUTHOR_INPUT_NEEDED") for question in rct["questions"])
    ml = reporting.audit("We evaluate a machine-learning benchmark dataset with ablations and baseline models.")
    assert ml["guideline_id"] == "ml_benchmark"
    report = reporting.audit("We conducted a randomized controlled trial.", inapplicable=["harms"])
    assert next(item for item in report["items"] if item["id"] == "harms")["status"] == "not_applicable"
    assert reporting.audit("We prove a theorem for all graphs.")["guideline_id"] is None


def test_availability_audit_and_local_digest(tmp_path):
    missing = availability.audit("No statements here.")
    assert missing["data"]["status"] == "missing" and missing["questions"]
    weak = availability.audit("Data Availability: Data available upon request from the corresponding author.")
    assert weak["data"]["status"] == "weak"
    full = availability.audit(
        "Data Availability: Data are deposited at https://zenodo.org/record/123 under CC BY 4.0.\n"
        "Code Availability: Code is at https://github.com/example/repo under MIT.")
    assert full["data"]["status"] == "present" and full["code"]["status"] == "present"
    assert full["data"]["identifiers"] and "CC BY 4.0" in full["data"]["licenses"]
    data = tmp_path / "dataset.csv"
    data.write_text("a,b\n1,2\n")
    records = availability.local_digests(tmp_path, [{"file": "dataset.csv"}])
    assert "dataset.csv" in records


def test_screening_latex_equations_bib_and_skip():
    lines = [r"\documentclass{article}",
             r"\begin{equation}x=1\end{equation}",
             r"\begin{equation}\label{eq:a}y=2\end{equation}",
             r"\begin{algorithm}\label{alg:a}\end{algorithm}",
             r"\cite{missing,known}",
             r"\ref{eq:a}"]
    warnings = screening.lint(lines, bib_text="@article{known,\n title={T}\n}\n@article{known,\n title={U}\n}\n")
    issues = {w["issue"] for w in warnings}
    assert "missing equation label" in issues
    assert "missing caption" in issues
    assert "duplicate bib key known" in issues
    assert "citation key missing from bib missing" in issues
    assert screening.lint_info(["plain markdown text"])["status"] == "skipped"
    assert screening.lint_info(lines)["status"] == "checked"


def test_consistency_caption_and_terms():
    lines = ["Figure 1. Values are mean ± SD and 95% CI is shown.", "GraphNet and Graph Net both appear."]
    issues = {w["issue"] for w in screening.consistency_warnings(lines, term_groups=[["GraphNet", "Graph Net"]])}
    assert any("SD and CI" in issue for issue in issues)
    assert any("term variant" in issue for issue in issues)


def test_dossier_falsifier_negative_dataset_and_alternatives(tmp_path):
    root = tmp_path
    (root / "paper.txt").write_text("Baseline 100 ms. Proposed 80 ms.")
    (root / "data.csv").write_text("x\n1\n")
    lines = (root / "paper.txt").read_text().splitlines()
    base = dict(types=["measurement"], sections=[dict(section="results", line=1,
                quote="Baseline 100 ms.", relation="supports")])
    data = {"record": dict(base, alternatives=[dict(explanation="E", test="T", outcome="untested")],
            falsifiers=[dict(criterion="F", outcome="unreported")],
            negative_results=[dict(result="No gain", outcome="untested")],
            datasets=[dict(file="data.csv", identifier="10.1234/data", license="CC BY 4.0")])}
    (root / "map.json").write_text(json.dumps(data["record"]))
    parsed = dossier.read(root, root / "map.json", lines, {"pages": {}, "displays": {}})
    assert "data.csv" in parsed["files"]
    # Untested alternative with evidence is rejected.
    data["record"]["alternatives"] = [dict(explanation="E", test="T", outcome="untested", evidence="bad")]
    (root / "map.json").write_text(json.dumps(data["record"]))
    with pytest.raises(ValueError, match="Untested"):
        dossier.read(root, root / "map.json", lines, {"pages": {}, "displays": {}})
    # Anchored falsifier and negative result survive render, then detect file change.
    (root / "map.json").write_text(json.dumps(dict(base,
        alternatives=[dict(explanation="E", test="T", outcome="refuted", line=1, quote="Baseline 100 ms.")],
        falsifiers=[dict(criterion="F", outcome="tested", line=1, quote="Proposed 80 ms.")],
        negative_results=[dict(result="No gain", line=1, quote="Baseline 100 ms.")],
        datasets=[dict(file="data.csv")])))
    parsed = dossier.read(root, root / "map.json", lines, {"pages": {}, "displays": {}})
    text = "\n".join(dossier.render("C1", parsed))
    assert "Falsifier" in text and "Negative result" in text and "Dataset data.csv" in text
    (root / "data.csv").write_text("x\n2\n")
    assert list(dossier.changed(root, "C1", parsed))


def test_second_pass_model_mismatch():
    from second_pass import model_match
    assert model_match("gpt-6.3-astra", "gpt-6.3-astra-2026-01") == "matched"
    assert model_match("gpt-6.3-astra", "other-model") == "mismatch"
    assert model_match("gpt-6.3-astra", None) == "unknown"
    assert model_match("gpt-6.3-astra", "test") == "unknown"


def test_caption_labels_and_crop_layout_flags():
    labels = list(research_checks.candidates(
        "Supplementary Figure 3. S\nFigure B.1. B\nExtended Data Fig. 1. E\n"
        "Table S3. T\nScheme 2. S\nAlgorithm 1. A\n图 1. C\n表 2. T\n図 1. J\nالشكل ٢. Ar\n"
        "Figure 3 shows the result.\\nFig. 6 (middle) shows the result."))
    for expected in ("Supplementary Figure 3", "Figure B.1", "Extended Data Figure 1",
                     "Table S3", "Scheme 2", "Algorithm 1", "Figure 1", "Table 2", "Figure 2"):
        assert expected in labels
    assert not any(label == "Figure 3" or label == "Figure 6" for label in labels)
    flags = assess_crop([10, 10, 190, 190], 200, 200,
                        prose_rects=[[0, 0, 30, 20]], band_width=100, had_graphics=False)
    assert "prose_overlap" in flags and "spans_column" in flags and "no_graphics" in flags


def test_absence_provider_failure_and_unknown_result_count(tmp_path):
    root = tmp_path
    (root / "appendix.md").write_text("Appendix")
    record = dict(sources={"A": "appendix.md"}, absence={"W1": dict(
        locations=["methods"], terms=["ablation"], expected=["test"], sources=["paper"],
        provider_status="provider_failure", result_count=None)})
    parsed = review_scope.checked(root, record)
    assert parsed["absence"]["W1"]["result_count"] is None
    log = SimpleNamespace(audit={"inventory": parsed})
    assert list(review_scope.absence_issues(log))
    with pytest.raises(ValueError, match="null"):
        review_scope.checked(root, dict(sources={"A": "appendix.md"}, absence={"W1": dict(
            locations=["m"], terms=["t"], expected=["e"], sources=["paper"],
            provider_status="provider_failure", result_count=0)}))


def test_readiness_and_independence_receipts(session):
    root, run = session
    outline(run)
    verify(run)
    run("decision --confidence medium --reason Ready")
    key_self = dict(host="codex", model="same", role="self", exposure="session",
                    assignment="a", attempt="1")
    key_copy = dict(host="codex", model="same", role="specialist", exposure="fresh-context",
                    assignment="b", attempt="2")
    key_other = dict(host="other", model="different", role="specialist", exposure="fresh-context",
                     assignment="c", attempt="3")
    a, b, c = (review_queue.independent_receipt(k) for k in (key_self, key_copy, key_other))
    assert not a["independent_pass"]
    assert b["independence_group"] == a["independence_group"]
    assert not review_queue.independent_pair(b, a)
    assert not review_queue.independent_pair(b, review_queue.independent_receipt(key_copy))
    assert review_queue.independent_pair(b, c)
    log = cli.load_log(root)
    state = readiness.readiness(log, root)
    assert state["status"] == "PASS" and not state["blockers"]
    advised = readiness.readiness(log, root, advisories=["one optional note"])
    assert advised["status"] == "PASS_WITH_ADVISORIES"
    from test_review_skill import PAPER
    (root / "paper.md").write_text(PAPER + "extra line\n")
    blocked = readiness.readiness(log, root)
    assert blocked["status"] == "BLOCKED" and blocked["blocker_ids"]


def test_pixel_privacy_state_unresolved():
    state = {"pixel_privacy": {"1": {"status": "unresolved"}}}
    assert list(visual_evidence.privacy_issues(state))
    visual_evidence.mark_pixel_review(state, 1, "reviewer", "Checked pixels visually")
    assert not list(visual_evidence.privacy_issues(state))


def test_retraction_sweep_dry_run_and_unknown(tmp_path):
    result = research_checks.retraction_sweep(
        ["10.1234/a", "not-a-doi", "10.1234/a", ""], dry_run=True)
    assert result["dois"] == ["10.1234/a"] and result["invalid"]
    def fail_fetch(doi):
        raise RuntimeError("provider outage")
    result = research_checks.retraction_sweep(["10.1234/a"], dry_run=False, fetch=fail_fetch)
    assert result["results"]["10.1234/a"]["status"] == "unknown"
    result = research_checks.retraction_sweep(["10.1234/a"], dry_run=False,
        fetch=lambda doi: {"title": "T", "notices": [{"kind": "retraction", "doi": "10.1234/n"}]})
    assert result["results"]["10.1234/a"]["status"] == "retracted"


def test_revision_preservation_context_bound():
    issues = list(reconciliation.preservation_issues(
        "Group A reached 20% and Group B reached 80%.",
        "Group A reached 80% and Group B reached 20%."))
    assert any("Moved" in issue or "Lost" in issue for issue in issues)
    assert list(reconciliation.preservation_issues("DOI 10.1234/x, 20%.", "DOI 10.1234/x, 80%."))
