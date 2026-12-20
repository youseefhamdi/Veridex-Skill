"""Keep the offline chart, downloadable data and published counts in sync."""
import json
from pathlib import Path
import re

DOCS = Path(__file__).resolve().parents[1] / "docs"


def test_reviewfact_chart():
    html = (DOCS / "index.html").read_text()
    chart = json.loads(re.search(r'id="counts">(.*?)</script>', html)[1])
    runs = json.loads((DOCS / "reviewfact.json").read_text())["runs"]
    assert chart.keys() == runs.keys()
    for run, fields in runs.items():
        for field, row in fields.items():
            total, errors, tp, fp, abstained = chart[run][field]
            assert [total, errors, tp, fp, abstained] == [
                row[k] for k in ("total", "positive", "tp", "fp", "abstained")
            ]
            assert round(tp / (tp + fp), 5) == row["precision"]
            assert round(tp / errors, 5) == row["recall"]
            assert errors - tp == row["fn"]
        assert chart[run]["all"] == [
            a + b for a, b in zip(chart[run]["nlp"], chart[run]["science"])
        ]
    assert chart["paired_after"]["all"] == [744, 372, 92, 26, 177]


def test_operation_recording():
    log = json.loads((DOCS / "operations.json").read_text())
    html = (DOCS / "index.html").read_text()
    assert json.loads(re.search(r'id="operations">(.*?)</script>', html)[1]) == log
    assert [op["operation"] for op in log] == ["init", "screen", "reason", "objection", "audit"]
    assert all(op["elapsed_ms"] >= 0 for op in log)
    assert len(log[1]["output"]["candidates"]) == 8
    assert {row["kind"] for row in log[2]["output"]["audits"]} == {"test", "cross-section"}
    assert log[3]["output"] == json.loads((DOCS.parent / "examples/objections.json").read_text())
    assert "before export" in log[4]["output"]


def test_screening_table_matches_recorded_counts():
    runs = json.loads((DOCS / "reviewfact.json").read_text())["runs"]
    readme = (DOCS.parent / "README.md").read_text().replace("**", "")
    html = (DOCS / "index.html").read_text()
    assert 'value="paired" selected' in html
    for key, name, tp, fp in [
        ("paired_after", "Revised search", 92, 26),
        ("single", "Single-pass screen", 131, 39),
        ("paired", "Paired screen (experimental)", 170, 61),
    ]:
        row = runs[key]["all"]
        assert (row["tp"], row["fp"]) == (tp, fp)
        accuracy = (tp + 372 - fp) / 744
        assert (f"| {name} | {tp} | {fp} | {accuracy:.2%} | "
                f"{tp/(tp+fp):.2%} | {tp/372:.2%} |") in readme


def test_benchmark_highlights_match_saved_scores():
    screen = json.loads((DOCS / "biomedical.json").read_text())["after"]
    recall = screen["tp"] / screen["truth"]
    precision = screen["tp"] / screen["flagged"]
    visual = json.loads((DOCS / "visual-trial.json").read_text())
    for version in ("original", "variant"):
        assert visual[version]["accuracy"] == 1
        assert visual[version]["false_alarms"] == 0
    for page in (DOCS.parent / "README.md", DOCS / "index.html",
                 DOCS / "veridex-evaluation.svg", DOCS / "film.md"):
        text = page.read_text()
        assert f"{recall:.2%}" in text and f"{precision:.2%}" in text
        assert "24" in text and "synthetic" in text.lower()
