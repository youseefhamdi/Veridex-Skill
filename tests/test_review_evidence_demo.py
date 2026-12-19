"""Exercise the optional review gate with fixed proposals, without a live host."""
import pytest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))
from astra_review import apply, plan
from reasoning import evaluate


@pytest.mark.parametrize("lines,reason,gate", [
    ([], "The response rate is wrong.", "missing source"),
    ([1], "32/100*100=41", "calculation failed or ungrounded"),
])
def test_unsupported_criticism(lines, reason, gate):
    docs = [dict(paper="demo", lines=["32 of 100 enrolled students responded."],
                 comments={"rate": "The primary response rate was 41 percent."})]
    packet = plan(docs)
    answer = {k: packet[k] for k in ("model", "effort", "plan")}
    answer["answers"] = {"rate": dict(label="F", lines=lines, reason=reason)}
    row = apply(evaluate(docs), packet, answer)["claims"][0]
    assert row["gate"] == gate
    assert row["suggestion"] == row["verdict"] == "insufficient"


def test_manuscript_replay_separates_advice_from_verdict():
    import json
    from pathlib import Path
    import subprocess
    import sys
    script = Path(__file__).resolve().parents[1] / "examples/check_criticism.py"
    rows = json.loads(subprocess.check_output([sys.executable, str(script)]))
    assert [r["gate"] for r in rows] == [
        "missing source", "calculation failed or ungrounded", "advisory"]
    assert [r["suggestion"] for r in rows] == ["insufficient", "insufficient", "contradicted"]
    assert all(r["verdict"] == "insufficient" for r in rows)
