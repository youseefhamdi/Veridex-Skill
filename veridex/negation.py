"""Detect whether an English prefix negates the trend word that follows it."""

from __future__ import annotations

import re

_APOSTROPHES = str.maketrans("’‘", "''")
_DISCOURSE = re.compile(
    r",\s*(?:however|therefore|thus|indeed|moreover|furthermore|"
    r"nevertheless|nonetheless|in\s+fact|of\s+course|for\s+example)\s*,"
)
_POSITIVE = re.compile(
    r"\b(?:not\s+(?:only|just|merely|simply|solely|least|to\s+mention|"
    r"surprisingly|unexpectedly)|"
    r"no\s+(?:doubt|question|wonder|matter|less|more\s+than|fewer\s+than|"
    r"later\s+than)|without\s+(?:doubt|question|fail|exception)|nothing\s+but)\b"
)
_BREAK = re.compile(
    r"[.!?;:,]|\b(?:but|however|although|though|whereas|while|"
    r"nevertheless|nonetheless|despite|in\s+spite\s+of|unless|except|"
    r"apart\s+from|aside\s+from|other\s+than)\b"
)
_DOUBLE = re.compile(
    r"\b(?:not\s+(?:uncommon|unusual|infrequent|atypical|insignificant|"
    r"unexpected|unprecedented|unclear|untrue|unrelated|irrelevant|unsuccessful)|"
    r"not\s+(?:true|the\s+case)\s+that\s+(?:there\s+(?:is|was)\s+)?no)\b"
)
_NEG = re.compile(
    r"\b(?:no|not|never|none|nothing|nobody|nowhere|neither|nor|without|"
    r"cannot|\w+n't|fail(?:s|ed|ing)?\s+to|failures?\s+to|unable|incapable|"
    r"unwilling|unlikely|impossible|improbable|hardly|"
    r"lack(?:s|ed|ing)?|absence|absent|devoid|"
    r"free\s+(?:of|from)|far\s+from|rather\s+than|instead\s+of|"
    r"as\s+opposed\s+to|rul(?:e|es|ed|ing)\s+out|reject(?:s|ed|ing)?|"
    r"refut(?:e|es|ed|ing)|den(?:y|ies|ied|ying)|"
    r"refus(?:e|es|ed|ing)\s+to|evidence\s+against|(?<!a )little\s+"
    r"(?:evidence|sign|indication|support|change|difference))\b"
)

def trend_negated(prefix: str) -> bool:
    """Return True when *prefix* negates a following trend word."""
    if not isinstance(prefix, str) or not prefix:
        return False
    clause = prefix.lower().translate(_APOSTROPHES)
    clause = _DISCOURSE.sub(" ", clause)
    clause = _POSITIVE.sub(" ", clause)
    clause = re.sub(r"\banything\s+but\b", "hardly", clause)
    clause = _BREAK.split(clause)[-1]
    clause = " ".join(clause.split()[-16:])
    clause = _DOUBLE.sub(" ", clause)
    no_nor = re.sub(r"\bnor\b", " ", clause)
    if no_nor != clause and _NEG.search(no_nor):
        clause = no_nor
    parts = re.split(r"\b(?:and|or)\b", clause)
    if len(parts) > 1 and _NEG.search(parts[-1]):
        clause = parts[-1]
    return sum(1 for _ in _NEG.finditer(clause)) % 2 == 1
