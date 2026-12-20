"""Offline blinded expert evaluation. No model calls, manuscript upload or release decisions."""

import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from random import Random
import re
import secrets


def require(ok, message):
    if not ok:
        raise ValueError(message)


def token(s):
    return isinstance(s, str) and bool(re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", s))


def canonical(obj):
    return sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def labels(row, field):
    values = row[field]
    require(
        isinstance(values, list)
        and all(map(token, values))
        and len(set(values)) == len(values),
        "Invalid " + field,
    )
    return set(values)


def adjudicate(votes, fields):
    """Two independent ballots, a third adjudication only if the first two differ."""
    require(
        isinstance(votes, list) and len(votes) in (2, 3),
        "Require two readers and adjudicate disagreements",
    )
    ids = set()
    for vote in votes:
        require(
            token(vote["expert"]) and bool(vote["reason"].strip()),
            "Missing expert or reasoning",
        )
        ids.add(vote["expert"].casefold())
        require(set(vote["judgment"]) == set(fields), "Incomplete ballot")
        for f in fields:
            if f != "decision":
                labels(vote["judgment"], f)
    require(len(ids) == len(votes), "Expert identities must be distinct")

    def comparable(v):
        return {
            k: sorted(x) if isinstance(x, list) else x for k, x in v["judgment"].items()
        }

    disagree = comparable(votes[0]) != comparable(votes[1])
    require(
        len(votes) == 2 + disagree,
        "Supply a third independent ruling only on disagreement",
    )
    return votes[-1]["judgment"]


def freeze(protocol):
    require(
        protocol.get("identity_checked") is True and protocol.get("blinded") is True,
        "Coordinator must verify identities and blinding",
    )
    require(
        type(protocol["repeats"]) == int and protocol["repeats"] >= 2,
        "Repeat each assignment",
    )
    require(protocol["cases"] and protocol["arms"], "Missing cases or arms")
    keys = {}
    assignments = {}
    seen = set()
    for arm, config in protocol["arms"].items():
        require(
            token(arm)
            and all(token(config[k]) for k in ("client", "model", "effort", "version")),
            "Missing host provenance",
        )
        for k in ("archive", "prompt"):
            require(
                re.fullmatch("[0-9a-f]{64}", config[k]), "Freeze SHA-256 fingerprints"
            )
    for case, row in protocol["cases"].items():
        require(
            token(case) and all(token(row[k]) for k in ("family", "field", "venue")),
            "Use opaque case identifiers",
        )
        require(
            re.fullmatch("[0-9a-f]{64}", row["source"]) and row["source"] not in seen,
            "Duplicate or invalid manuscript hash",
        )
        seen.add(row["source"])
        key = adjudicate(row["ballots"], ["decision", "defects", "strengths"])
        require(
            token(key["decision"]) and key["decision"] not in ("failed", "abstain"),
            "Invalid reference decision",
        )
        require(not labels(key, "defects") & labels(key, "strengths"), "Keys overlap")
        require(
            not set(key["defects"] + key["strengths"])
            & {"decision", "unsupported", "other", "unresolved"},
            "Reserved category",
        )
        keys[case] = key
        for arm in protocol["arms"]:
            for repeat in range(protocol["repeats"]):
                assignments[secrets.token_hex(12)] = dict(
                    case=case, arm=arm, repeat=repeat
                )
    return dict(protocol=protocol, keys=keys, assignments=assignments)


def blinded(lock, runs):
    """No provider, confidence, repeat, recommendation, or reference key in these packets."""
    require(
        set(runs) == set(lock["assignments"]),
        "Missing or unexpected assignments. Include failures.",
    )
    packets = []
    for uid, slot in lock["assignments"].items():
        run = runs[uid]
        case = lock["protocol"]["cases"][slot["case"]]
        require(
            run["source"] == case["source"]
            and run["config"] == lock["protocol"]["arms"][slot["arm"]],
            "Run provenance differs from frozen schedule",
        )
        require(
            token(run["decision"])
            and type(run["completed"]) == bool
            and run["completed"] == (run["decision"] != "failed"),
            "Record failed attempts explicitly",
        )
        require(
            isinstance(run["findings"], dict)
            and all(
                token(k) and isinstance(v, str) and v.strip()
                for k, v in run["findings"].items()
            ),
            "Supply redacted, individually identified findings",
        )
        require(
            run["completed"] or not run["findings"], "Failed runs cannot be credited"
        )
        p = run["confidence"]
        require(
            (
                p is None
                if run["decision"] in ("failed", "abstain")
                else type(p) in (float, int) and 0 <= p <= 1
            ),
            "Supply a decision probability only for recommendations",
        )
        packet = dict(id=uid, source=case["source"], findings=run["findings"])
        packets.append(dict(packet, digest=canonical(packet)))
    secrets.SystemRandom().shuffle(packets)
    return packets


def ratio(a, b):
    return a / b if b else None


def summarize(rows):
    tp = sum(len(r["hits"]) for r in rows)
    fp = sum(r["fp"] for r in rows)
    decisions = [r for r in rows if r["confidence"] is not None]
    clean = [r for r in rows if not r["n"] and r["completed"]]
    unresolved = sum(r.get("unresolved", 0) for r in rows)
    return dict(
        assigned=len(rows),
        families=len({r["family"] for r in rows}),
        completed=sum(r["completed"] for r in rows),
        abstained=sum(r["decision"] == "abstain" for r in rows),
        decisions=len(decisions),
        correct=sum(r["correct"] for r in rows),
        true_major=tp,
        false_major=fp,
        serious=sum(r["n"] for r in rows),
        unresolved_major=unresolved,
        precision=None if unresolved else ratio(tp, tp + fp),
        adjudicated_precision=ratio(tp, tp + fp),
        clean_assigned=sum(not r["n"] for r in rows),
        recall=ratio(tp, sum(r["n"] for r in rows)),
        clean=len(clean),
        false_per_clean=ratio(sum(r["fp"] for r in clean), len(clean)),
        strength_recall=ratio(
            sum(r["credited"] for r in rows), sum(r["strengths"] for r in rows)
        ),
        decision_agreement=ratio(sum(r["correct"] for r in decisions), len(decisions)),
        agreement_all=ratio(sum(r["correct"] for r in rows), len(rows)),
        brier=ratio(
            sum((r["confidence"] - r["correct"]) ** 2 for r in decisions),
            len(decisions),
        ),
    )


def intervals(rows):
    clusters = defaultdict(list)
    for r in rows:
        clusters[r["family"]].append(r)
    if len(clusters) < 2:
        return None
    rng = Random(73)
    samples = defaultdict(list)
    families = list(sorted(clusters))
    for _ in range(2000):
        result = summarize(
            [r for f in rng.choices(families, k=len(families)) for r in clusters[f]]
        )
        for metric in (
            "precision",
            "recall",
            "false_per_clean",
            "agreement_all",
            "strength_recall",
            "brier",
        ):
            if result[metric] is not None:
                samples[metric].append(result[metric])
    return {
        k: dict(
            valid=len(v),
            bounds=[sorted(v)[int(q * (len(v) - 1))] for q in (0.025, 0.975)],
        )
        for k, v in samples.items()
    }


def evaluate(lock, runs, ratings):
    packets = blinded(lock, runs)
    expected = {p["id"]: p for p in packets if p["findings"]}
    require(set(ratings) == set(expected), "Adjudicate all nonempty packets")
    groups = defaultdict(list)
    paired = defaultdict(list)
    for uid, slot in lock["assignments"].items():
        arm, case = slot["arm"], slot["case"]
        meta = lock["protocol"]["cases"][case]
        key = lock["keys"][case]
        run = runs[uid]
        hits = set()
        credited = set()
        fp = 0
        if uid in expected:
            ballot = ratings[uid]
            require(
                ballot["digest"] == expected[uid]["digest"],
                "Changed findings after blinding",
            )
            # Values are finding IDs grouped by expert key, or unsupported / other.
            categories = set(key["defects"] + key["strengths"]) | {
                "unsupported",
                "other",
            }
            require(
                len(categories) == len(key["defects"] + key["strengths"]) + 2,
                "Reserved label",
            )
            if any("unresolved" in v["judgment"] for v in ballot["votes"]):
                categories.add("unresolved")
            verdict = adjudicate(ballot["votes"], categories)
            for vote in ballot["votes"]:
                ids = [v for group in vote["judgment"].values() for v in group]
                require(
                    len(ids) == len(set(ids)) and set(ids) == set(run["findings"]),
                    "Classify every finding once in each ballot",
                )
            hits = {k for k in key["defects"] if verdict[k]}
            credited = {k for k in key["strengths"] if verdict[k]}
            fp = len(verdict["unsupported"])
        row = dict(
            family=meta["family"],
            hits=hits,
            fp=fp,
            unresolved=len(verdict.get("unresolved", [])) if uid in expected else 0,
            n=len(key["defects"]),
            credited=len(credited),
            strengths=len(key["strengths"]),
            decision=run["decision"],
            confidence=run["confidence"],
            correct=int(run["decision"] == key["decision"]),
            completed=run["completed"],
        )
        groups[arm, meta["field"], meta["venue"]].append(row)
        paired[case, slot["repeat"], arm] = row
    comparisons = defaultdict(list)
    for case, meta in lock["protocol"]["cases"].items():
        slots = [
            (s["repeat"], s["arm"])
            for s in lock["assignments"].values()
            if s["case"] == case
        ]
        for (i, a), (j, b) in combinations(sorted(slots), 2):
            if i != j and a != b:
                continue
            x, y = paired[case, i, a], paired[case, j, b]
            comparisons[a, b, meta["field"], meta["venue"]].append((x, y))
    stability = []
    for (a, b, field, venue), pairs in sorted(comparisons.items()):
        valid = [
            (x, y)
            for x, y in pairs
            if x["confidence"] is not None and y["confidence"] is not None
        ]
        stability.append(
            dict(
                arms=[a, b],
                field=field,
                venue=venue,
                pairs=len(pairs),
                both_decided=len(valid),
                same_decision=ratio(
                    sum(x["decision"] == y["decision"] for x, y in valid), len(valid)
                ),
                verified_defect_jaccard=ratio(
                    sum(len(x["hits"] & y["hits"]) for x, y in pairs),
                    sum(len(x["hits"] | y["hits"]) for x, y in pairs),
                ),
            )
        )
    return dict(
        release_authorized=False,
        stability=stability,
        groups=[
            dict(
                arm=a,
                field=f,
                venue=v,
                **summarize(rows),
                family_bootstrap_95=intervals(rows),
            )
            for (a, f, v), rows in sorted(groups.items())
        ],
    )


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "Duplicate JSON key")
    return dict(pairs)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["freeze", "blind", "score"])
    p.add_argument("input", type=Path)
    p.add_argument("--digest")
    p.add_argument("--runs", type=Path)
    p.add_argument("--ratings", type=Path)
    p.add_argument("--runs-digest")
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()

    def read(path):
        require(path is not None, "Missing record file")
        return json.loads(path.read_text(), object_pairs_hook=unique)

    obj = read(args.input)
    if args.action == "freeze":
        out = freeze(obj)
    else:
        require(
            canonical(obj) == args.digest, "Use the independently recorded lock digest"
        )
        runs = read(args.runs)
        if args.action == "blind":
            print("runs", canonical(runs))
        else:
            require(
                args.runs_digest == canonical(runs), "Run record changed after blinding"
            )
        out = (
            blinded(obj, runs)
            if args.action == "blind"
            else evaluate(obj, runs, read(args.ratings))
        )
    with args.output.open("x") as f:
        json.dump(out, f, indent=2, allow_nan=False)
    print(canonical(out))


if __name__ == "__main__":
    import os

    os.umask(0o077)
    main()
