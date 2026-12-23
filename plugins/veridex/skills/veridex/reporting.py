"""Local study-type reporting-guideline selection. Never a quality score."""
from __future__ import annotations

import json
import re
from pathlib import Path

CATALOG = Path(__file__).with_name("reporting_guidelines.json")


def _catalog_text():
    if hasattr(__loader__, "get_data") and hasattr(__loader__, "archive"):
        return __loader__.get_data(str(CATALOG)).decode("utf-8")
    return CATALOG.read_text(encoding="utf-8")


def catalog():
    data = json.loads(_catalog_text())
    if not isinstance(data, dict) or not isinstance(data.get("guidelines"), dict):
        raise ValueError("Invalid reporting guideline catalog")
    return data


def _normalize_type(study_type):
    if not isinstance(study_type, str) or not study_type.strip():
        return None
    key = study_type.strip().casefold().replace("-", "_").replace(" ", "_")
    aliases = {
        "rct": "consort", "randomized_controlled_trial": "consort",
        "randomised_controlled_trial": "consort", "trial": "consort",
        "animal": "arrive", "animal_research": "arrive",
        "observational": "strobe", "observational_study": "strobe",
        "cohort": "strobe", "case_control": "strobe", "cross_sectional": "strobe",
        "systematic_review": "prisma", "meta_analysis": "prisma", "scoping_review": "prisma",
        "ml": "ml_benchmark", "machine_learning": "ml_benchmark", "benchmark": "ml_benchmark",
        "ml_benchmark": "ml_benchmark", "case_report": "care", "qualitative": "coreq",
    }
    return aliases.get(key, key)


def classify(text, study_type=None):
    """Return a guideline id from an explicit type or conservative text cues."""
    guidelines = catalog()["guidelines"]
    explicit = _normalize_type(study_type)
    if explicit:
        if explicit not in guidelines:
            raise ValueError("Unknown study type")
        return explicit
    if not isinstance(text, str):
        return None
    lowered = text.casefold()
    scores = {}
    for gid, guide in guidelines.items():
        score = 0
        for keyword in guide.get("keywords", []):
            word = str(keyword).casefold()
            if word and re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", lowered):
                score += 2 if " " in word or len(word) > 4 else 1
        if score:
            scores[gid] = score
    if not scores:
        return None
    order = ["prisma", "consort", "arrive", "strobe", "ml_benchmark", "care", "coreq"]
    return max(scores, key=lambda gid: (scores[gid], -order.index(gid) if gid in order else 0))


def select(text, study_type=None):
    guide_id = classify(text, study_type)
    if not guide_id:
        return None
    guide = dict(catalog()["guidelines"][guide_id])
    guide["id"] = guide_id
    return guide


def _reported(text, item):
    lowered = text.casefold()
    if item.get("id", "").replace("_", " ") in lowered:
        return True
    return any(str(k).casefold() in lowered for k in item.get("keywords", []))


def audit(text, study_type=None, *, reported=None, inapplicable=None):
    """Check guideline item presence without treating absence as poor design."""
    if not isinstance(text, str):
        raise ValueError("Supply manuscript text")
    reported = {str(v) for v in (reported or [])}
    inapplicable = {str(v) for v in (inapplicable or [])}
    guide = select(text, study_type)
    if guide is None:
        return dict(study_type=study_type, guideline_id=None, guideline_name=None,
                    reviewed_on=catalog().get("reviewed_on"), items=[], questions=[])
    items, questions = [], []
    for item in guide["items"]:
        if item["id"] in inapplicable:
            status = "not_applicable"
        elif item["id"] in reported or _reported(text, item):
            status = "reported"
        else:
            status = "not_reported"
            questions.append(f"AUTHOR_INPUT_NEEDED: {guide['name']} item '{item['label']}' is not reported. Ask the authors or record not reported; do not score it as a design flaw.")
        items.append(dict(id=item["id"], label=item["label"], status=status))
    return dict(study_type=guide.get("applies_to"), guideline_id=guide["id"],
                guideline_name=guide["name"], reviewed_on=catalog().get("reviewed_on"),
                items=items, questions=questions)


def tasks(text, study_type=None, *, inapplicable=None):
    """Return host tasks for missing guideline items; no numeric scoring."""
    report = audit(text, study_type, inapplicable=inapplicable)
    result = []
    for item in report["items"]:
        if item["status"] == "not_applicable":
            continue
        result.append(dict(
            id=f"reporting/{report['guideline_id']}/{item['id']}",
            guideline=report["guideline_name"],
            item=item["label"],
            status=item["status"],
            instruction=(
                "Check whether this reporting item is present in the manuscript. "
                "A missing item becomes an author question or 'not reported'; it is never "
                "automatically a weakness or a quality score. Distinguish not reported "
                "from not applicable. Use uncertain when the item cannot be assessed."
            ),
            input=dict(guideline=report["guideline_name"], item=item["label"], status=item["status"]),
        ))
    return result
