"""Evaluate sentence selection without persisting manuscript text or modifying the scorer."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "veridex"))
from screening import scan

TEST_SHA = "574672e34b3ebbf605f84d9266cec468729453e6b1e5babf9d2f6eeba711ee53"


def evaluate(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != TEST_SHA:
        raise ValueError("Expected the pinned biomedical test_labels.json")
    groups = {k: {"selected": 0, "correct": 0} for k in ("primary", "additional", "union")}
    log = SimpleNamespace(claims=[], audit={})
    papers = sentences = positives = 0
    for paper in map(json.loads, data.splitlines()):
        lines = paper["sentences"]
        truth = {i for i, label in enumerate(paper["labels"], 1) if int(label)}
        result = scan(log, lines, reference=False, abstract=True)
        primary = {r["line"] for r in result["candidates"]}
        secondary = {r["line"] for r in result["secondary"]}
        for name, selected in (("primary", primary), ("additional", secondary-primary),
                               ("union", primary | secondary)):
            groups[name]["selected"] += len(selected)
            groups[name]["correct"] += len(selected & truth)
        papers += 1
        sentences += len(lines)
        positives += len(truth)
    for item in groups.values():
        n, tp = item["selected"], item["correct"]
        item.update(false_prompts=n-tp, precision=tp/n if n else None, recall=tp/positives)
    return dict(test_sha256=TEST_SHA, papers=papers, sentences=sentences,
                annotated_sentences=positives, groups=groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    print(json.dumps(evaluate(parser.parse_args().data), indent=2))
