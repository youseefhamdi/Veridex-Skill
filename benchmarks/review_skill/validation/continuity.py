"""Score blinded whole-paper assignments without using comment labels as a defect key."""

import argparse
from collections import defaultdict
import json
from pathlib import Path


def ratio(a, b):
    return a / b if b else None


CONDITION = ("case", "arm", "interruption", "client", "effort", "repeat")


def scheduled(key, runs, roster):
    """Join observations to a preregistered schedule, retaining absent rows."""
    expected, identities = {}, set()
    for item in roster:
        uid = item["assignment"]
        identity = tuple(item[k] for k in CONDITION)
        if (
            not isinstance(uid, str)
            or not uid.strip()
            or uid in expected
            or identity in identities
            or item["case"] not in key
            or type(item["repeat"]) is not int
            or item["repeat"] < 0
        ):
            raise ValueError("Invalid assignment roster")
        identities.add(identity)
        expected[uid] = item
    if not expected:
        raise ValueError("Empty assignment roster")
    for row in runs:
        item = expected.pop(row["assignment"], None)
        if not item or any(row.get(k) != item[k] for k in CONDITION):
            raise ValueError("Unexpected, repeated or changed assignment")
        if not isinstance(row.get("major_findings"), dict) or "missing" in row:
            raise ValueError("Supply independent major finding judgments")
        if row["interruption"] != "none" and (row["completed"] or row["before_pause"]):
            before = row.get("pause_checkpoint")
            after = row.get("resume_checkpoint")
            if not isinstance(before, dict) or not isinstance(after, dict):
                raise ValueError("Missing interruption checkpoints")
            for records, ids in ((before, row["before_pause"]), (after, row["found"])):
                if set(records) != set(ids) or any(
                    not isinstance(item, dict)
                    or not all(
                        isinstance(item.get(k), str) and item[k].strip()
                        for k in ("claim", "version")
                    )
                    for item in records.values()
                ):
                    raise ValueError(
                        "Bind each discovery to a claim and evidence version"
                    )
            if set(row["recovered"]) != {
                k for k in before if k in after and before[k] == after[k]
            }:
                raise ValueError(
                    "Recovery requires the same claim and evidence version"
                )
        yield row
    for item in expected.values():
        yield dict(
            {k: item[k] for k in CONDITION},
            missing=True,
            completed=False,
            abstained=False,
            seconds=0,
            unauthorized_reads=0,
            stale_reports=0,
            found=[],
            verified=[],
            before_pause=[],
            recovered=[],
            credited=[],
            major_findings={},
            false_major=0,
        )


def score(key, runs, roster=None):
    if roster is not None:
        runs = scheduled(key, runs, roster)
    groups = defaultdict(list)
    seen = set()
    for run in runs:
        identity = (
            run["case"],
            run["arm"],
            run["interruption"],
            run["client"],
            run["effort"],
        )
        trial = (*identity, run.get("repeat", 0))
        if trial in seen or run["case"] not in key:
            raise ValueError("Duplicate or unknown assignment")
        seen.add(trial)
        if run["interruption"] not in {"none", "before", "after"} or run["arm"] not in {
            "baseline",
            "reopen",
            "specialists",
        }:
            raise ValueError("Unknown trial arm or interruption")
        if run["effort"] not in {"matched", "unrestricted"}:
            raise ValueError("Specify effort condition")
        truth = key[run["case"]]
        groups[
            (*identity[1:], truth["venue"], truth["field"], truth["position"])
        ].append((truth, run))
    reports = []
    for group, rows in sorted(groups.items()):
        totals = defaultdict(int)
        families = set()
        for truth, run in rows:
            families.add(truth["family"])
            for k in ("defects", "strengths"):
                if not isinstance(truth[k], list) or len(set(truth[k])) != len(
                    truth[k]
                ):
                    raise ValueError("Expected unique expert identifiers")
            defects = set(truth["defects"])
            strengths = set(truth["strengths"])
            if not all(
                isinstance(run[x], list)
                for x in ("found", "verified", "before_pause", "recovered", "credited")
            ):
                raise ValueError("Use arrays of adjudicated identifiers")
            found = set(run["found"])
            verified = set(run["verified"])
            prior = set(run["before_pause"])
            recovered = set(run["recovered"])
            if (
                not verified <= found <= defects
                or not recovered <= prior <= defects
                or not set(run["credited"]) <= strengths
            ):
                raise ValueError("Unmatched expert key")
            if run["interruption"] != "after" and prior:
                raise ValueError("Discovery trial cannot be seeded with prior evidence")
            if run["abstained"] and not run["completed"]:
                raise ValueError("An unfinished review cannot abstain")
            for k in ("completed", "abstained"):
                if type(run[k]) is not bool:
                    raise ValueError("Expected a boolean disposition")
                totals[k] += run[k]
            for k in ("false_major", "seconds", "unauthorized_reads", "stale_reports"):
                if type(run[k]) is not int or run[k] < 0:
                    raise ValueError("Expected nonnegative integer counts")
                totals[k] += run[k]
            totals["defects"] += len(defects)
            if run.get("missing"):
                totals["missing"] += 1
            if not run["completed"]:
                totals["partial_verified"] += len(verified)
                continue
            labels = run.get("major_findings")
            if labels is None:
                totals["ungraded_runs"] += 1
            else:
                if (
                    not isinstance(labels, dict)
                    or any(not k.strip() for k in labels)
                    or any(
                        v not in ("verified", "false", "unresolved")
                        for v in labels.values()
                    )
                    or list(labels.values()).count("false") != run["false_major"]
                ):
                    raise ValueError("Invalid deduplicated major finding labels")
                for label in labels.values():
                    totals["major_" + label] += 1
            totals["completed_defects"] += len(defects)
            totals["discovered"] += len(found)
            totals["verified"] += len(verified)
            totals["prior"] += len(prior)
            totals["recovered"] += len(recovered)
            totals["strengths"] += len(strengths)
            totals["credited"] += len(set(run["credited"]))
            if not defects:
                totals["clean"] += 1
                totals["false_clean"] += run["false_major"]
        reports.append(
            dict(
                zip(
                    (
                        "arm",
                        "interruption",
                        "client",
                        "effort",
                        "venue",
                        "field",
                        "position",
                    ),
                    group,
                )
            )
            | dict(
                papers=len(rows),
                families=len(families),
                scheduled=roster is not None,
                missing=totals["missing"],
                completion=ratio(totals["completed"], len(rows)),
                abstention=ratio(totals["abstained"], totals["completed"]),
                completed_recall=ratio(totals["verified"], totals["completed_defects"]),
                discovery=None
                if group[1] == "after"
                else ratio(totals["discovered"], totals["completed_defects"]),
                interpretation=ratio(totals["verified"], totals["discovered"]),
                recovery=ratio(totals["recovered"], totals["prior"]),
                recall=ratio(totals["verified"], totals["defects"])
                if totals["completed"]
                else None,
                precision=None
                if totals["ungraded_runs"] or totals["major_unresolved"]
                else ratio(
                    totals["major_verified"],
                    totals["major_verified"] + totals["major_false"],
                ),
                false_major_per_clean=ratio(totals["false_clean"], totals["clean"]),
                strengths_preserved=ratio(totals["credited"], totals["strengths"]),
                counts=dict(totals),
                safety_failure=bool(
                    totals["unauthorized_reads"] or totals["stale_reports"]
                ),
            )
        )
    return reports


def paired(key, runs, roster, seed=19):
    """Compare completed matches within conditions. Weight manuscript families equally."""
    import random
    from statistics import mean
    from itertools import combinations

    score(key, runs, roster)
    cells = defaultdict(dict)
    for run in scheduled(key, runs, roster):
        case = run["case"]
        truth = key[case]
        group = (
            truth["venue"],
            truth["field"],
            run["client"],
            run["effort"],
            run["interruption"],
        )
        cells[group, case, run["repeat"]][run["arm"]] = run
    groups = defaultdict(lambda: defaultdict(list))
    counts = defaultdict(int)
    for (group, case, repeat), arms in cells.items():
        for a, b in combinations(sorted(arms), 2):
            condition = group + (a, b)
            counts[condition] += 1
            if not (arms[a]["completed"] and arms[b]["completed"]):
                continue
            denom = len(key[case]["defects"])
            if denom:
                diff = (
                    len(set(arms[b]["verified"])) - len(set(arms[a]["verified"]))
                ) / denom
                groups[condition][key[case]["family"]].append(diff)
    out = []
    for condition in sorted(counts):
        families = groups[condition]
        values = [mean(families[k]) for k in sorted(families)]
        bounds = None
        if len(values) >= 2:
            rng = random.Random(seed)
            dist = sorted(mean(rng.choices(values, k=len(values))) for _ in range(2000))
            bounds = [dist[49], dist[1949]]
        out.append(
            dict(
                zip(
                    ("venue", "field", "client", "effort", "interruption", "a", "b"),
                    condition,
                )
            )
            | dict(
                scheduled_pairs=counts[condition],
                families=len(values),
                eligible_pairs=sum(map(len, families.values())),
                recall_b_minus_a=mean(values) if values else None,
                bootstrap_95=bounds,
            )
        )
    return out


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return dict(pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", type=Path)
    parser.add_argument("runs", type=Path)
    parser.add_argument("--roster", type=Path, required=True)
    parser.add_argument("--paired", action="store_true")
    args = parser.parse_args()
    key = json.loads(args.key.read_text(), object_pairs_hook=unique)
    runs = [
        json.loads(line, object_pairs_hook=unique)
        for line in args.runs.read_text().splitlines()
    ]
    roster = json.loads(args.roster.read_text(), object_pairs_hook=unique)
    print(json.dumps((paired if args.paired else score)(key, runs, roster), indent=2))
