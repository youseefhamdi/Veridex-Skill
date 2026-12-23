"""Conference scales shared by the CLI, models and demo."""
import math
from typing import Dict, List

# ---------------------------------------------------------------------------
# Conference rating-scale definitions
#
# Sources (fetched 2026-07-02):
#   ICML 2026:    https://icml.cc/Conferences/2026/ReviewerInstructions
#   NeurIPS 2026: https://neurips.cc/Conferences/2026/MainTrackHandbook
#   ACL / EMNLP:  https://aclrollingreview.org/reviewform  (ARR, Feb 2025+)
#   ICLR 2026:    {0,2,4,6,8,10} per https://arxiv.org/pdf/2511.15462
#                 (label text adapted from the prior {1,3,5,6,8,10} scale;
#                  exact 2026 wording is only on the OpenReview form itself)
# ---------------------------------------------------------------------------

CONFERENCE_SCALES: Dict[str, Dict] = {
    "iclr": {
        "name": "ICLR 2026",
        "scores": [0, 2, 4, 6, 8, 10],
        "labels": {
            10: "Strong accept — should be highlighted at the conference",
            8:  "Accept — good submission",
            6:  "Marginally above the acceptance threshold",
            4:  "Marginally below the acceptance threshold",
            2:  "Reject — not good enough",
            0:  "Strong reject",
        },
    },
    "icml": {
        "name": "ICML 2026",
        "scores": [1, 2, 3, 4, 5, 6],
        "labels": {
            6: "Strong Accept — technically flawless, exceptional impact",
            5: "Accept — technically solid, high impact",
            4: "Weak Accept — solid contribution, some weaknesses limit impact",
            3: "Weak Reject — clear merits but weaknesses outweigh",
            2: "Reject — e.g. technical flaws, weak evaluation, poor reproducibility",
            1: "Strong Reject — e.g. well-known results, impossible to judge contribution",
        },
    },
    "neurips": {
        "name": "NeurIPS 2026",
        "scores": [1, 2, 3, 4, 5, 6],
        "labels": {
            6: "Strong Accept — technically flawless, groundbreaking impact",
            5: "Accept — technically solid, high potential value",
            4: "Borderline Accept — acceptance reasons outweigh rejection reasons",
            3: "Borderline Reject — rejection reasons outweigh acceptance reasons",
            2: "Reject — technical flaws, weak evaluation, inadequate reproducibility",
            1: "Strong Reject — well-known results or unaddressed ethical considerations",
        },
    },
    "acl": {
        "name": "ACL (ARR)",
        "scores": [1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5],
        "labels": {
            5:   "Consider for Award",
            4.5: "Borderline Award",
            4:   "Conference — could be accepted to an *ACL conference",
            3.5: "Borderline Conference",
            3:   "Findings — could be accepted to Findings of ACL",
            2.5: "Borderline Findings",
            2:   "Resubmit next cycle — needs substantial revisions",
            1.5: "Resubmit after next cycle — revisions cannot be completed in one cycle",
            1:   "Do not resubmit — paper has to be fully redone",
        },
    },
    "emnlp": {
        "name": "EMNLP (ARR)",
        "scores": [1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5],
        "labels": {
            5:   "Consider for Award",
            4.5: "Borderline Award",
            4:   "Conference — could be accepted to an *ACL conference",
            3.5: "Borderline Conference",
            3:   "Findings — could be accepted to Findings of ACL",
            2.5: "Borderline Findings",
            2:   "Resubmit next cycle — needs substantial revisions",
            1.5: "Resubmit after next cycle — revisions cannot be completed in one cycle",
            1:   "Do not resubmit — paper has to be fully redone",
        },
    },
}

DEFAULT_CONFERENCE = "iclr"


def get_valid_scores(conference: str) -> List:
    """Return the list of valid score values for a conference."""
    key = conference.lower()
    if key not in CONFERENCE_SCALES:
        raise ValueError(
            f"Unknown conference '{conference}'. "
            f"Supported: {', '.join(CONFERENCE_SCALES.keys())}"
        )
    return CONFERENCE_SCALES[key]["scores"]


def validate_score(score, conference: str) -> None:
    """Raise ValueError if score is not a numeric value on the conference scale."""
    valid = get_valid_scores(conference)
    scale = CONFERENCE_SCALES[conference.lower()]
    if (isinstance(score, bool) or not isinstance(score, (int, float))
            or not math.isfinite(score) or score not in valid):
        raise ValueError(
            f"Score {score} is not valid for {scale['name']}. "
            f"Valid scores: {valid}"
        )


def format_score_with_scale(score, conference: str) -> str:
    """Format a score with its conference scale context."""
    key = conference.lower()
    scale = CONFERENCE_SCALES.get(key)
    if not scale:
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ValueError(f"Score {score} is not valid")
        return str(score)
    validate_score(score, conference)
    label = scale["labels"].get(score, "")
    name = scale["name"]
    hi = max(scale["scores"])
    if label:
        return f"{score}/{hi} ({name}: {label})"
    return f"{score}/{hi} ({name})"
