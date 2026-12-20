"""Replay synthetic responses with the installed CLI, without model calls."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from collections import Counter

here = Path(__file__).resolve().parent
for line in (here / "lock.txt").read_text().splitlines():
    digest, name = line.split()
    if hashlib.sha256((here / name).read_bytes()).hexdigest() != digest:
        raise ValueError("Synthetic input changed")
cli = here.parents[2] / "veridex/review_cli.py"
run = json.loads(subprocess.check_output([
    sys.executable, "-B", str(cli), "reason_batch", "--input", str(here / "docs.jsonl"),
    "--paired-screen", "--cloud", "codex", "--cloud-model", "gpt-6.3-astra",
    "--cloud-answers", str(here / "answers.json")]))
labels = json.loads((here / "labels.json").read_text())
if len(run["claims"]) != len(labels) or set(labels) != {r["uid"] for r in run["claims"]}:
    raise ValueError("Incomplete scoring population")
for field in ("engineering", "cs", "science", "all"):
    counts = Counter()
    for row in run["claims"]:
        uid = row["uid"]
        discipline, error = labels[uid]
        if field not in ("all", discipline):
            continue
        alert = row["suggestion"] == "contradicted"
        counts["pending"] += uid in run["pending_adjudication"]
        if error is None:
            counts["requests"] += 1
            counts["excluded_requests"] += uid in run["unscored_requests"]
            counts["request_alerts"] += alert
        else:
            counts[("tp" if error else "fp") if alert else ("fn" if error else "tn")] += 1
            counts["excluded_factual"] += uid in run["unscored_requests"]
    print(field, {key: counts[key] for key in ("tp","fp","tn","fn","pending","requests",
                                              "excluded_requests","request_alerts","excluded_factual")})
