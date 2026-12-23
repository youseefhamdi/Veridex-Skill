"""Short English hedge cues for reported changes."""
import re

_BREAK = re.compile(r"[.;:!?]|\b(?:but|yet|whereas|however|although)\b", re.I)
_CUE = re.compile(
    r"\b(?:may|might|could|would)\s+(?:(?:possibly|plausibly|well)\s+)?have\b|"
    r"\b(?:uncertain|unclear|unknown|unsure|doubtful)\s+(?:if|whether|that)\b|"
    r"\b(?:uncertainty|uncertain|unclear|unknown|unsure|doubtful)\b(?:\s+\w+){0,8}\s+"
    r"(?:whether|if|about|regarding|remains?|persists?|surrounds?|exists?)\b|"
    r"\bnot\s+(?:clear|known|certain|established|determined)\b|"
    r"\bremains?\s+(?:unknown|unclear|uncertain|open|unresolved)\b|"
    r"\b(?:cannot|can't|could not)\s+(?:determine|establish|tell|confirm)\b|"
    r"\b(?:inconclusive|insufficient|weak|limited|mixed)\s+evidence\b|"
    r"\b(?:possibly|perhaps|potentially|apparently|presumably)\b", re.I)


def trend_uncertain(prefix):
    text = _BREAK.split(prefix.replace("’", "'"))[-1]
    return bool(_CUE.search(" ".join(text.split()[-14:])))
