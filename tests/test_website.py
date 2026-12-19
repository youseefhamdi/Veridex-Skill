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
