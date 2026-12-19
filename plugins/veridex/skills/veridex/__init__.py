"""Veridex — evidence-based scientific paper review."""

from .reviewer_memory import ReviewLog, ReviewMemory, CONFERENCE_SCALES

EvidenceLedger = ReviewLog

__all__ = ["EvidenceLedger", "ReviewLog", "ReviewMemory", "CONFERENCE_SCALES"]
