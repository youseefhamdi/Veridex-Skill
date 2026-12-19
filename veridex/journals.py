"""Project-defined review questions and editorial recommendations for journal self-review."""
import argparse
import json
from pathlib import Path
import re

HERE = Path(__file__).parent
if HERE.name == "review.zip" and HERE.is_file():
    HERE = HERE.parent
JOURNALS = json.loads((HERE / "journals.json").read_text(encoding="utf-8"))
CRITERIA = ("fit", "contribution", "validation")
LABELS = {"accept": "Accept", "minor": "Minor revision", "major": "Major revision", "reject": "Reject"}


def normalize(name):
    return re.sub(r"[^a-z0-9]", "", name.casefold())


ALIASES = {normalize(alias): key for key, profile in JOURNALS.items()
           for alias in [key, profile["name"], profile["publisher"] + key, *profile.get("aliases", [])]}


def journal_id(name):
    key = ALIASES.get(normalize(name))
    if not key:
        raise argparse.ArgumentTypeError(f"Unknown journal {name!r}. Run journals to list supported titles.")
    return key


def recommendations(key):
    return JOURNALS[key].get("recommendations", list(LABELS))


def describe(key):
    profile = JOURNALS[key]
    print(f"{key.upper()} — {profile['name']} ({profile['publisher']})")
    print(profile["url"])
    for criterion in CRITERIA:
        print(f"{criterion}: {profile[criterion]}")
    print("Recommendations:", ", ".join(recommendations(key)), "or --abstain")


def display(args):
    if args.journal:
        describe(args.journal)
    else:
        for key, profile in JOURNALS.items():
            print(f"{profile['publisher']:9} {key:8} {profile['name']}")


def decision_errors(key, decision):
    rec = decision.get("recommendation")
    if decision.get("abstain"):
        return ["Abstention cannot include a recommendation"] if rec or decision.get("revision") else []
    if rec not in recommendations(key):
        return [f"Choose --recommendation from {', '.join(recommendations(key))} or --abstain"]
    if rec in ("major", "minor") and not (decision.get("revision") or "").strip():
        return ["Specify a concrete --revision and how to verify it"]
    return []


def render(log, include_evidence):
    profile = JOURNALS[log.conference]
    d = log.audit["decision"]
    verdict = "Abstained" if d["abstain"] else LABELS[d["recommendation"]]
    lines = ["", "## Journal assessment", "", f"**[{profile['name']}]({profile['url']})**",
             "", f"**Reviewer recommendation: {verdict}**", "", "Veridex assessment for manuscript preparation."]
    for criterion in CRITERIA:
        row = log.audit["journal"][criterion]
        links = [f"[{point}](#point-{point})" for point in row["points"]]
        cites = " (" + ", ".join(links) + ")" if include_evidence else ""
        lines.extend(["", f"**{criterion.title()}** — {row['finding']}{cites}"])
    if d.get("revision"):
        lines.extend(["", "**Requested changes** — " + d["revision"]])
    if d.get("weakness"):
        lines.append(f"Required for {d['weakness']} ({d['effort']}) — {d['acceptance']}")
        if d.get("alternative"):
            lines.append("Why a smaller change is insufficient — " + d["alternative"])
        if d.get("optional"):
            lines.append("Optional improvement — " + d["optional"])
    return lines
