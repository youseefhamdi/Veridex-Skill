"""Synthetic controls only. No manuscript fixtures or manuscript-specific rules."""
from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))
from reasoning import audit, evaluate
from numeric_evidence import pdf_layout


@pytest.mark.parametrize("style", [
    "{a}/{b} observations\n{p}%",
    "Completion was {p}% ({a}/{b} readings).",
    "WER was {p}% ({a:,}\nedits/{b:,} reference words).",
    "CER was {p}% ({a:,}/{b:,}\ncharacters).",
    "| Cohort | Events | N | Rate |\n|---|---|---|---|\n| Adult | {a} | {b} | {p}% |",
])
@pytest.mark.parametrize("a,b", [(7,19), (0,32), (1201,3703), (30,30), (1,900)])
def test_counterfactual_pairs(style, a, b):
    for shift, verdict in [(0, "supported"), (3 if a < b else -3, "contradicted")]:
        lines = style.format(a=a,b=b,p=f"{100*a/b+shift:.2f}").splitlines()
        rows = list(audit(lines))
        assert [r["verdict"] for r in rows] == [verdict]
        assert rows[0]["quote"] in "\n".join(lines)


@pytest.mark.parametrize("text", [
    "weighted rate was 10% (2/4)", "10% (5/0)", "95% CI (3/12)",
    "3/8 trials\n\n75%", "0/4 trials\n95% confidence interval",
    "Abstract\n71%\nIV. Results\n72%", "12/20 trials\n80% or 60%",
    "2/4 participants\n3/8 participants\nAdjusted rate 41%",
    "Abstract—Week one recovery was 70%.\n2. Results\nWeek two recovery was 60%.",
    "| Arm | Events | N | N | Rate |\n|---|---|---|---|---|\n| A | 1 | 2 | 3 | 60% |",
])
def test_ambiguous(text):
    assert all(r["verdict"] == "insufficient" for r in audit(text.splitlines()))


def test_rates_above_100_and_rounding():
    assert next(audit(["WER was 125% (5/4 words)"]))["verdict"] == "supported"
    assert next(audit(["WER was 130% (5/4 words)"]))["verdict"] == "contradicted"
    assert next(audit(["Response was 125% (5/4)"]))["verdict"] == "insufficient"
    assert next(audit(["Rate was 13% (1/8)"]))["verdict"] == "supported"


def test_cross_section_evidence():
    lines = ["Abstract—Adult recovery was 41%.", "IV. Results", "Adult recovery was 32%."]
    result = evaluate([dict(paper="test", lines=lines, comments={})])
    row, = result["audits"]
    assert row["other_line"] == 1 and row["line"] == 3
    assert row["other_quote"] == lines[0]
    assert result["coverage"]["test"]["remaining_percentage_lines"] == [1,3]


def test_pdf_mapping_and_wrong_column():
    import pymupdf
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((40,80), "7/28 records")
        page.insert_text((340,80), "50%")
        data = pdf.tobytes()
        lines = page.get_text().splitlines()
    mapping = pdf_layout(data, lines)
    assert mapping[1][0] == mapping[2][0] == 1
    assert pdf_layout(data, ["changed"] + lines) == {}
    row, = audit(lines, mapping)
    assert row["verdict"] == "insufficient"
    assert next(audit(lines, {1:(1,0,[0,0,20,10]),2:(2,0,[0,10,20,20])}))["verdict"] == "insufficient"


def test_wilson_conventions_and_bad_upper_limit():
    lines = ["Rate, 95% Wilson CI", "Outcome", "3/3 samples", "100%", "[43.8, 100]"]
    boxes = [[80,90,155,100],[10,50,50,60],[10,60,50,70],[170,50,195,60],[170,60,222,70]]
    layout = {i:(1,int(i>1),box) for i,box in enumerate(boxes,1)}
    for interval, verdict in [("[43.8, 100]", "supported"), ("[43.9, 100]", "supported"),
                              ("[43.9, 93]", "contradicted")]:
        lines[-1] = interval
        rate, ci = audit(lines,layout)
        assert rate["verdict"] == "supported" and ci["verdict"] == verdict
    lines[0] = "Rate, 95% bootstrap CI"
    assert len(list(audit(lines,layout))) == 1


def test_forward_wrapped_and_rounding_consistency():
    assert next(audit(["1,250/5,000 responses", "(29%)"]))["verdict"] == "contradicted"
    assert not list(audit(["Abstract", "Accuracy was 67%.", "Results", "Accuracy was 66.7%."]))


def test_synthetic_pdf_pairs():
    """Generate unseen operands and shifted copies, with actual PDF extraction."""
    import pymupdf
    import random
    rng = random.Random(3187)
    with pymupdf.open() as doc:
        for _ in range(24):
            n = rng.randrange(1500, 9000)
            a = rng.randrange(100, n-100)
            for shift in (0, 1):
                page = doc.new_page()
                page.insert_text((50,90), f"Observed rate was {100*a/n+shift:.2f}% ({a:,}/{n:,}\nobservations).")
        data = doc.tobytes()
        lines = "\n\n".join(p.get_text() for p in doc).splitlines()
    layout = pdf_layout(data, lines)
    results = evaluate([dict(paper="synthetic", lines=lines, comments={}, _layout=layout)])
    rows = results["audits"]
    assert [r["page"] for r in rows] == list(range(1,49))
    assert [r["verdict"] for r in rows] == ["supported","contradicted"]*24


def test_bound_rate_claims_retain_scope_and_complete_evidence():
    result = evaluate([dict(paper="study",lines=["Adult recovery was 66.7% (20/30","participants)."],
        comments={"a":"Adult recovery was 60%.", "b":"Child recovery was 60%.",
                  "c":"Adult recovery was 67%.", "d":"Adult recovery was 66.7%."})])
    assert [r["verdict"] for r in result["claims"]] == [
        "contradicted", "insufficient", "insufficient", "supported"]
    assert result["claims"][0]["edges"][0]["lines"] == [1,2]
