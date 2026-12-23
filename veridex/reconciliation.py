"""Local comparison of supplied drafts, run manifests and plot transcriptions."""
import csv
from fractions import Fraction
from hashlib import sha256
from io import StringIO
import json

from dossier import local
from science import number, text


def load_input(root, data, name):
    raw = local(root, name)
    data["files"][name] = sha256(raw).hexdigest()
    return raw.decode("utf-8-sig")


def mean_check(raw, spec):
    if not isinstance(spec, dict):
        raise ValueError("Supply a series object")
    column = text(spec, "column")
    text(spec, "unit")
    aggregation = spec.get("aggregation", "mean")
    if aggregation not in ("mean", "weighted_mean"):
        raise ValueError("Choose mean or weighted_mean")
    if spec.get("missing", "reject") != "reject":
        raise ValueError("Missing measurements must be rejected")
    weighted = aggregation == "weighted_mean"
    if weighted and (spec.get("missing") != "reject" or spec.get("rounding") != "absolute_tolerance"):
        raise ValueError("Declare missing=reject and rounding=absolute_tolerance for weighted plots")
    if spec.get("rounding", "absolute_tolerance") != "absolute_tolerance":
        raise ValueError("Unsupported rounding policy")
    if not weighted and "weight_column" in spec:
        raise ValueError("Specify weighted_mean to use weights")
    weight = text(spec, "weight_column") if weighted else None
    rows = csv.DictReader(StringIO(raw), strict=True)
    try:
        if not rows.fieldnames or rows.fieldnames.count(column) != 1:
            raise ValueError("Choose one unambiguous numeric CSV column")
        if weighted and (weight == column or rows.fieldnames.count(weight) != 1):
            raise ValueError("Choose a separate unique weight column")
        total, count, denominator = Fraction(), 0, Fraction()
        for row in rows:
            if None in row or None in row.values():
                raise ValueError("Ragged run CSV")
            w = Fraction(number(text(row, weight))) if weighted else 1
            if w <= 0:
                raise ValueError("Use positive weights")
            total += w * Fraction(number(text(row, column)))
            denominator += w
            count += 1
    except csv.Error as exc:
        raise ValueError("Malformed run CSV") from exc
    if not count:
        raise ValueError("Empty run CSV")
    plotted = Fraction(number(text(spec, "plotted")))
    tolerance = Fraction(number(text(spec, "tolerance")))
    if tolerance < 0:
        raise ValueError("Negative plot tolerance")
    mean = total / denominator
    result = dict(mean=str(mean), count=count, matches=abs(mean-plotted) <= tolerance)
    if weighted:
        result.update(aggregation=aggregation, weight_sum=str(denominator))
    return result


def compare(root, data):
    record = data["record"]
    ids = [text(item, "run") for item in record.get("artifacts", [])]
    if len(ids) != len(set(ids)):
        raise ValueError("Reject duplicate artifact run ID")
    replies = record.get("replies", [])
    if not isinstance(replies, list):
        raise ValueError("Supply a list of replies")
    reply_ids = []
    for reply in replies:
        if not isinstance(reply, dict):
            raise ValueError("Supply a reply object")
        key = reply.get("objection")
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Supply a reply objection ID")
        reply_ids.append(key)
    if len(reply_ids) != len(set(reply_ids)):
        raise ValueError("Reject duplicate reply objection ID")
    results = {}
    def read(field):
        return load_input(root, data, text(record, field))

    panels = {}
    for figure in record.get("figures", []):
        if "measure" in figure and "panel" not in figure:
            raise ValueError("Identify the measured panel")
        if "panel" not in figure:
            continue
        panel = text(figure, "panel")
        figure["panel"] = panel
        text(figure, "finding")
        key = (figure["page"], figure["label"], panel)
        if key in panels:
            raise ValueError("Duplicate figure panel")
        panels[key] = figure["role"]
        if "measure" in figure:
            text(figure, "measure")
            if figure["role"] not in ("plot", "table"):
                raise ValueError("Use a quantitative panel for measured evidence")

    if "manifest" in record:
        manifest = json.loads(read("manifest"))
        if not isinstance(manifest, dict) or not all(
                k.strip() and isinstance(v, str) and v.strip() for k,v in manifest.items()):
            raise ValueError("Supply a run ID to filename object")
        runs = {r["run"]:r.get("file") for r in record.get("artifacts", [])}
        results["manifest"] = dict(unlinked=sorted(manifest.keys()-runs.keys()),
                                   unlisted=sorted(runs.keys()-manifest.keys()),
                                   different=sorted(k for k in runs.keys() & manifest.keys()
                                                    if runs[k] != manifest[k]))
    for item in record.get("artifacts", []):
        if "series" in item:
            key = (item.get("page"), item["figure"], text(item, "panel"))
            if type(key[0]) is not int or panels.get(key) not in ("plot", "table"):
                raise ValueError("Link the series to a recorded plot or table panel")
            raw = load_input(root, data, text(item, "file"))
            results.setdefault("series", {})[item["run"]] = mean_check(raw, item["series"])

    previous = " ".join(read("previous").split()) if "previous" in record else None
    if previous == "":
        raise ValueError("Empty previous draft")
    prior = json.loads(read("prior_status")) if "prior_status" in record else {}
    states = {"resolved", "partial", "open"}
    if not isinstance(prior, dict) or any(not k.strip() or not isinstance(v,str) or v not in states
                                          for k,v in prior.items()):
        raise ValueError("Supply prior objection IDs with resolved, partial or open status")
    # Map many-to-many revision lineage explicitly. A split is resolved only if every
    # successor is resolved. Reusing an ID is an implicit one-to-one link.
    lineage = {}
    for reply in replies:
        key = reply["objection"]
        parents = reply.get("prior_ids", [])
        if (not isinstance(parents, list) or not all(isinstance(k, str) and k in prior for k in parents)
                or len(set(parents)) != len(parents)):
            raise ValueError("Supply distinct prior objection IDs from prior_status")
        for parent in set(parents) | ({key} if key in prior else set()):
            lineage.setdefault(parent, []).append(key)
    missing = sorted(prior.keys() - lineage.keys())
    if missing:
        results["unmatched_prior"] = missing
    for reply in replies:
        key = reply["objection"]
        if "status" not in reply and previous is None and "prior_status" not in record:
            continue
        status = text(reply, "status")
        if status not in ("changed", "clarified", "declined", "planned", "open"):
            raise ValueError("Unknown reply status")
        if (status in ("changed", "clarified")) != ("line" in reply):
            raise ValueError("Anchor changes and clarifications, explain other responses as pending")
        outcome = text(reply, "outcome")
        if outcome not in states or (outcome == "resolved" and status in ("planned", "open")):
            raise ValueError("Invalid revision outcome")
        detail = dict(status=status, outcome=outcome)
        if key in prior:
            detail.update(prior=prior[key], regression=prior[key]=="resolved" and outcome!="resolved")
        if "quote" in reply:
            detail["anchor"] = ("unknown" if previous is None else
                                "pre-existing" if " ".join(reply["quote"].split()) in previous else "new")
        results.setdefault("replies", {})[key] = detail
    if lineage:
        results["lineage"] = {}
        for parent, successors in sorted(lineage.items()):
            statuses = [results["replies"][k]["outcome"] for k in successors]
            outcome = "resolved" if all(s == "resolved" for s in statuses) else (
                "open" if all(s == "open" for s in statuses) else "partial")
            results["lineage"][parent] = dict(successors=sorted(successors), outcome=outcome,
                                               regression=prior[parent]=="resolved" and outcome!="resolved")
    for alt in record.get("alternatives", []):
        if "outcome" in alt or "evidence" in alt:
            text(alt, "outcome")
            text(alt, "evidence")
    if results:
        data["comparisons"] = results
