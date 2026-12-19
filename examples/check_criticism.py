"""Run three fixed reviewer proposals through the real verifier without a model."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "veridex"))
from astra_review import apply, plan
from reasoning import evaluate


def check():
    lines = (ROOT / "examples/response-study.md").read_text().splitlines()
    if "| 32 | 100 | 32% |" not in lines[20] or "| 32 | 78 | 41% |" not in lines[21]:
        raise ValueError("Check the Table 1 references before replaying the example.")
    docs = [dict(paper="response-study", lines=lines,
                 comments={"rate": "The primary response rate was 32 percent."})]
    packet = plan(docs)
    results = []
    # Each fixture proposes rejecting the same true statement.
    for ids, reason in [([], "The abstract says 41%."),
                        ([21, 22], "32/100*100=41"),
                        ([21], "32/100*100=32")]:
        answer = {k: packet[k] for k in ("model", "effort", "plan")}
        answer["answers"] = {"rate": dict(label="F", lines=ids, reason=reason)}
        row = apply(evaluate(docs), packet, answer)["claims"][0]
        results.append(dict(lines=ids, reason=reason, gate=row["gate"],
                            suggestion=row["suggestion"], verdict=row["verdict"]))
    return results


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
