"""Regression tests for the verification-engine audit findings (23 Dec 2026)."""
import datetime
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))

import astra_review
import calibration
import cloud_batch
import constraints
import percent_math
import precision
import premise_search
import propositions
import prose_math
import rating_scales
import reasoning
import reconciliation
import research_checks
import retrieval
import science
import screening
import semantic
import stat_verify
import triage
from grounding import signals
from negation import trend_negated


def eval_claim(source, claim):
    return reasoning.evaluate(
        [dict(paper="p", lines=[source], comments={"c": claim})]
    )["claims"][0]


# M1: contractions, cannot/won't, irregular past, grounding polarity.
@pytest.mark.parametrize("source,claim", [
    ("The team didn't record energy.", "The team recorded energy."),
    ("It doesn't have errors.", "It has errors."),
    ("It cannot report errors.", "It reports errors."),
    ("It won't report errors.", "It reports errors."),
    ("The team did not build X.", "The team built X."),
    ("The team did not write X.", "The team wrote X."),
])
def test_negation_contractions_and_irregular_past(source, claim):
    row = eval_claim(source, claim)
    assert row["verdict"] == "contradicted"


def test_literal_contraction_polarity_and_double_negation():
    key, negated = reasoning.literal(reasoning.norm("It didn't record energy."))
    assert negated is True and "did not" not in key and "recorded" in key
    key2, negated2 = reasoning.literal(reasoning.norm("It cannot report errors."))
    assert negated2 is True and key2 == "it reports errors"
    assert reasoning.literal("it does not not work")[1] is False


def test_grounding_negation_regex_handles_contraction():
    ev = dict(quote="Matched cohort response increased to 25%.", shared=3, coverage=.8)
    assert signals("Matched cohort response didn't decrease to 25%.", ev) == []


# M2: LaTeX normalization across evaluate/resolve/bound_rates/grounded.
def test_latex_evaluate_matches_plain_fixture():
    plain = ["Abstract", "Response was 41%.", "Results", "Response was 32%."]
    tex = [r"\section{Abstract}", r"Response was 41\%.", r"\section{Results}", r"Response was 32\%."]
    verdicts = []
    for lines in (plain, tex):
        result = reasoning.evaluate(
            [dict(paper="p", lines=lines, comments={
                "a": "Response was 41%.", "b": "Response was 50%."})]
        )
        verdicts.append([r["verdict"] for r in result["claims"]])
        assert [a["verdict"] for a in result["audits"]] == ["contradicted"]
    assert verdicts[0] == verdicts[1]
    for source, claim, verdict in [("The response was 40\\%.", "The response was 40%.", "supported"),
                                   ("The response was 40\\%.", "The response was 41%.", "contradicted")]:
        assert eval_claim(source, claim)["verdict"] == verdict


def test_latex_direct_resolve_and_grounded():
    lines = [r"The response was 40\%."]
    known = reasoning.facts(lines)
    assert any(e["verdict"] == "contradicted"
               for e in reasoning.resolve("The response was 41%.", lines, known))
    assert any(e["verdict"] == "supported"
               for e in reasoning.resolve("The response was 40%.", lines, known))
    assert constraints.grounded(r"50\%", ["50%"])
    assert constraints.grounded("50%", [r"50\%"])
    src = r"Response was 16/20 (80\%)."
    assert list(reasoning.bound_rates([src], list(reasoning.audit([src]))))


# M3: unit parser spacing, per/superscript units, area prose.
def test_spaced_units_are_not_concatenated_into_prefix():
    assert constraints.grounded("The latency was 10 m s", ["The latency was 10 ms"]) is False
    assert list(constraints.quantities("50 m s")) != list(constraints.quantities("50 ms"))
    assert list(constraints.quantities("50 m s"))[0][1] != list(constraints.quantities("50 ms"))[0][1]


@pytest.mark.parametrize("statement,quote", [
    ("50 m per second", "50 m/s"),
    ("50 m/s", "50 m per second"),
    ("50 m s\u207b\u00b9", "50 m/s"),
    ("50 m/s", "50 m s-1"),
    ("50 percent per second", "50%/s"),
    ("10\u00a0ms", "10 ms"),
])
def test_equivalent_compound_units_ground(statement, quote):
    assert constraints.grounded(statement, [quote]) is True


def test_area_prose_is_validated_without_unrecognized_unit():
    import arithmetic
    for text in ("Area is 1 m \u00d7 1 m = 1 m\u00b2",
                 "The rectangle has 2 m \u00d7 3 m = 6 m\u00b2."):
        assert list(arithmetic.problems(text)) == []
    assert constraints.grounded("The area is 1 m \u00d7 1 m = 1 m\u00b2",
                                ["1 m \u00d7 1 m = 1 m\u00b2"])
    assert list(arithmetic.problems("2 m \u00d7 3 m = 6 m"))


# M4: forward count/percentage rows bind to claims.
def test_forward_rate_binding_and_contradiction():
    assert eval_claim("Response was 16/20 (80%).", "Response was 80%.")["verdict"] == "supported"
    assert eval_claim("Response was 16/20 (80%).", "Response was 90%.")["verdict"] == "contradicted"
    assert eval_claim("Response was 80% (16/20).", "Response was 90%.")["verdict"] == "contradicted"
    findings = list(reasoning.bound_rates(
        ["Response was 16/20 (80%)."], list(reasoning.audit(["Response was 16/20 (80%)."]))))
    assert [f[0][2] for f in findings] == [80]
    ambiguous = list(reasoning.audit(["12/20 trials\n80% or 60%"]))
    assert all(row["verdict"] == "insufficient" for row in ambiguous)


# M5: qualifier scoping in stat_verify and reasoning.measure.
@pytest.mark.parametrize("text", [
    "The baseline was adjusted for age, while 2 of 4 (90%) patients responded.",
    "We fitted an adjusted model, and 2 of 4 (90%) responded.",
    "The adjusted model gave 2 of 4 (90%) responses.",
    "The unadjusted t(28)=2.20, p=.001 and Bonferroni elsewhere.",
    "The adjusted model had t(28)=2.20, p=.001.",
])
def test_unrelated_qualifiers_do_not_suppress_calculation(text):
    verdicts = [row["verdict"] for row in stat_verify.checks(text)]
    assert verdicts and "insufficient" not in verdicts


@pytest.mark.parametrize("text", [
    "Bonferroni adjusted t(28)=2.20, p=.99",
    "The Bonferroni corrected test t(28)=2.20, p=.001.",
    "t(28)=2.20, p=.001 (adjusted for multiple comparisons in table)",
    "weighted 1/3 (35%)",
])
def test_relevant_qualifiers_still_hold_calculation(text):
    verdicts = [row["verdict"] for row in stat_verify.checks(text)]
    assert verdicts and all(verdict == "insufficient" for verdict in verdicts)


def test_measure_qualifiers_are_clause_scoped():
    assert reasoning.measure("Accuracy was 92% with more data.") is not None
    assert reasoning.measure("Within this cohort accuracy was 92%.") is not None
    assert reasoning.measure("The model must be fast; accuracy was 92%.") is not None
    assert reasoning.measure("Latency was about 20 ms.") is None
    assert reasoning.measure("Latency might be 20 ms.") is None
    assert eval_claim("Accuracy was 92% with more data.", "Accuracy was 93%.")["verdict"] == "contradicted"


# M6: percentage arithmetic suppression/parentheses/percent-of.
@pytest.mark.parametrize("text", [
    "10% + 20% = 35%",
    "Accuracy increased, and 10% + 20% = 35% of cases were excluded.",
    "10% + (20%) = 35%",
    "The error increased, 10% + 20% = 35%.",
    "20% of 50 is 12.",
])
def test_percent_errors_flagged(text):
    assert percent_math.invalid_percent_sums(text)
    import arithmetic
    assert list(arithmetic.problems(text))


@pytest.mark.parametrize("text", [
    "10% + 20% = 30%",
    "10% + 20% = 30.0%",
    "A 10% increase, then 10% + 20% = 32%.",
    "10% + 20% = 32% of the total",
    "20% of 50 is 10.",
])
def test_valid_or_relative_percent_statements_pass(text):
    assert percent_math.invalid_percent_sums(text) == []
    import arithmetic
    assert list(arithmetic.problems(text)) == []
    assert list(prose_math.percent_of_errors(text)) == []


# M7: shared bibliography/appendix headings and masks.
def test_reference_leaks_fixed_in_triage_precision_search():
    lines = ["Abstract", "Methods", "7 References", "[1] Baseline models were used."]
    assert triage.counters("No baselines reported", lines) == []
    assert precision.specific("The paper does not report baselines.", lines) == []
    bib = ["Trial performance shows improvement.", "References",
           "Trial performance improvement improvement improvement."]
    assert premise_search.Search(bib).find("trial performance improvement", 1) == [1]
    doc = dict(paper="p", lines=bib,
               comments={"c": "The trial performance improvement is unsupported."})
    assert astra_review.plan([doc])["tasks"]["c"]["candidates"] == [1]


@pytest.mark.parametrize("lines,last", [
    (["Abstract", "Our method improves accuracy.", "References", "[1] Ref.",
      "7 Appendix", "Extra results improve accuracy by 96%."], 6),
    (["Abstract", "Our method improves accuracy.", "References", "[1] Ref.",
      r"\appendix", r"\section{Extra}", "Extra results improve accuracy by 96%."], 7),
])
def test_numbered_and_tex_appendices_resume(lines, last):
    log = type("L", (), {"claims": [], "audit": {}})()
    assert last in {row["line"] for row in screening.scan(log, lines)["candidates"]}
    assert last in {line for line, _, _ in semantic.Index(lines).rows}
    assert last in retrieval.Graph(lines).bags


def test_prose_appendix_line_does_not_end_bibliography():
    lines = ["References", "[1] Baseline 95%.", "Appendix results show baseline 96%."]
    assert all(line != 3 for line, _, _ in semantic.Index(lines).rows)
    assert 3 not in retrieval.Graph(lines).bags
    assert premise_search.Search(lines).find("appendix results baseline 96", 5) == []


def test_clean_preserves_markdown_percent_and_strips_tex_comments():
    assert list(screening.clean([
        "Text 50% accuracy % comment 99%", "Next 80% accuracy."])) == [
        "Text 50% accuracy % comment 99%", "Next 80% accuracy."]
    assert list(screening.clean(["%% comment 50% accuracy", "Visible 90% accuracy."])) == [
        "", "Visible 90% accuracy."]
    assert list(screening.clean([
        r"\begin{verbatim}", "50% accuracy", r"\end{verbatim}", "Visible 90% accuracy."])) == [
        "", "", "", "Visible 90% accuracy."]


# M8: science comparison order, commas, Greek mu.
def test_science_comparison_order_with_units_and_commas():
    base = dict(kind="comparison", operation="difference", metric="m", unit="ms",
                split="t", cohort="c", run="r", expected="-2", tolerance="0")
    with pytest.raises(ValueError, match="order"):
        science.comparison(dict(base, quote="The score rose from 8 ms to 10 ms.",
                                values=["8", "10"]))
    after = science.comparison(dict(base, quote="The score rose from 8 ms to 10 ms.",
                                    values=["10", "8"]))
    assert after[0] == "conflict"  # difference is +2, not expected -2
    with pytest.raises(ValueError, match="order"):
        science.comparison(dict(base, quote="from 1,000 to 2,000", unit="ms",
                                values=["1000", "2000"], expected="-1000"))
    assert science.number("1,000") == 1000
    rec = dict(kind="comparison", operation="ratio", metric="m", unit="\u03bcs",
               split="t", cohort="c", run="r", quote="2 \u03bcs and 1 ms",
               values=["2", "1"], expected="0.002", tolerance="0.001",
               contexts=[
                   dict(row="1", column="a", metric="m", cohort="c", split="t", run="r", unit="\u03bcs"),
                   dict(row="2", column="b", metric="m", cohort="c", split="t", run="r", unit="ms")])
    assert science.comparison(rec)[0] == "consistent"


def test_stat_verify_grouped_comma_counts():
    assert stat_verify.checks("1,234/2,000 (61.7%)")[0]["verdict"] == "supported"
    assert stat_verify.checks("1,234 of 2,000 (61.7%)")[0]["verdict"] == "supported"
    assert stat_verify.checks("1,234/2000 (61.7%)")[0]["verdict"] == "supported"


# M9: causal negation, negated point, uncertainty, without exception idiom.
def test_research_checks_negated_causal_statements_pass():
    for point in (
        "No evidence exists that the drug causes recovery.",
        "It is not clear that the drug causes recovery.",
        "We do not claim the drug causes recovery.",
    ):
        research_checks.check_assertions(
            point, "The drug was associated with recovery.", {})


def test_research_checks_negated_point_rejected_against_positive_source():
    with pytest.raises(ValueError, match="Negated or uncertain"):
        research_checks.check_assertions(
            "Accuracy did not rise from 70% to 80%.",
            "Accuracy rose from 70% to 80%.", {})


def test_uncertainty_vocabulary_and_comma_endpoints():
    text = "Uncertainty remains about whether accuracy increased from 70% to 80%."
    assert research_checks.affirmative(research_checks.TREND, text) == []
    from uncertainty import trend_uncertain
    assert trend_uncertain(text[:text.index("increased")])
    research_checks.check_assertions(
        "Accuracy rose from 1,000 to 2,000.",
        "Accuracy rose from 1,000 to 2,000.", {})


def test_without_exception_is_affirmative():
    assert trend_negated("Without exception accuracy ") is False
    assert research_checks.affirmative(
        research_checks.TREND,
        "Without exception accuracy increased from 70% to 80%.")


# M10: citation author normalization matches metadata comparison.
def _record_author(tmp_path, family, cited):
    root = Path(tmp_path)
    src = root / "src.txt"
    src.write_text("A Title\nDOI: 10.1234/abc\nBody passage about rate.")
    cross = root / "cross.json"
    cross.write_text(json.dumps({"message": {
        "DOI": "10.1234/abc", "title": ["A Title"],
        "author": [{"family": family, "given": "Jose"}],
        "published": {"date-parts": [[2024, 1, 1]]}}}))
    args = SimpleNamespace(
        claim="C1", url="https://example.org/paper", query="q",
        passage="Body passage about rate.", comparison="match", source_file=src,
        published=datetime.date(2024, 1, 1), as_of=datetime.date(2025, 1, 1),
        relation="supports", standing="current", unavailable=None, authors=cited,
        crossref=True, crossref_file=cross, arxiv=None, doi="10.1234/abc",
        version="v1", retrieved=datetime.date(2025, 1, 2))
    audit = {"literature": {}, "confidential": False, "allow_search": True,
             "cutoff": "2025-01-01"}
    research_checks.record_work(audit, args)
    return audit["literature"]["C1"][0]


@pytest.mark.parametrize("family,cited", [
    ("Garcia", "Garc\u00eda"), ("O'Connor", "OConnor")])
def test_citation_author_diacritics_and_apostrophes_match(tmp_path, family, cited):
    row = _record_author(tmp_path, family, cited)
    assert row["author_match"] == "matched"
    assert row["metadata_checks"]["authors"] == "matched"
    assert research_checks.eligible(row)


def test_citation_author_mismatch_still_rejected(tmp_path):
    row = _record_author(tmp_path, "Garcia", "Wrong")
    assert row["author_match"] == "mismatch"
    assert research_checks.eligible(row) is False


# Minors m1-m10.
def test_body_claim_questions_are_never_claims():
    for text in ("Does the method outperform the baseline?",
                 "Can we show improvement?",
                 "What does our method propose?"):
        assert precision.body_claim(text, False) is False


def test_calibration_empty_metrics_are_unavailable_not_crash():
    assert calibration.metrics([], .5)["accuracy"] is None
    assert calibration.summarize(0, 0, 0, 0, 0)["accuracy"] is None


def test_rating_scale_rejects_bool_and_non_numeric():
    with pytest.raises(ValueError):
        rating_scales.validate_score(True, "acl")
    with pytest.raises(ValueError):
        rating_scales.format_score_with_scale(True, "acl")
    with pytest.raises(ValueError):
        rating_scales.validate_score("4", "acl")


def test_reconciliation_duplicate_replies_and_missing_alternatives(tmp_path):
    (tmp_path / "prev.txt").write_text("old draft text")
    rec = dict(artifacts=[], figures=[], previous="prev.txt",
               prior_status={"O1": "open"},
               replies=[dict(objection="O1", status="changed", line=1, outcome="partial"),
                        dict(objection="O1", status="open", outcome="open")],
               alternatives=[])
    with pytest.raises(ValueError, match="duplicate reply"):
        reconciliation.compare(tmp_path, {"record": rec, "files": {}})
    missing = dict(artifacts=[], figures=[], previous="prev.txt")
    reconciliation.compare(tmp_path, {"record": missing, "files": {}})


def test_model_identifier_configuration(monkeypatch):
    assert astra_review.MODEL == "gpt-6.3-astra"
    doc = dict(paper="p", lines=["The trial reported 20 cases."],
               comments={"c": "The trial reported 20 cases."})
    monkeypatch.setenv("VERIDEX_ASTRA_MODEL", "custom/hosted-model")
    assert astra_review.plan([doc])["model"] == "custom/hosted-model"
    assert cloud_batch.screen([doc], None)["model"] == "custom/hosted-model"
    assert cloud_batch.screen([doc], None, model="passed-model")["model"] == "passed-model"
