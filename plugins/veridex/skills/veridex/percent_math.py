"""Detect incorrect explicit sums and differences of percentages in text."""

import re
from decimal import Decimal, localcontext

_MINUS = "\u2212"
_SIGN = rf"[+\-{_MINUS}]?"
_NUMBER = rf"{_SIGN}(?:\d+(?:\.\d+)?|\.\d+)"
_PERCENT = r"\s*(?:\\%|%)"

_EQUATION = re.compile(
    rf"(?<![\w.%])(?P<a>{_NUMBER}){_PERCENT}\s*"
    rf"(?P<op>[+\-{_MINUS}])\s*"
    rf"(?:\(\s*(?P<b>{_NUMBER}){_PERCENT}\s*\)|(?P<b2>{_NUMBER}){_PERCENT})\s*=\s*"
    rf"(?:\(\s*(?P<c>{_NUMBER}){_PERCENT}\s*\)|(?P<c2>{_NUMBER}){_PERCENT})(?![\w%])"
)

_MATH_NEIGHBORS = frozenset("+-−*/×·÷=<>")
_BULLET_MARKS = frozenset("-*+")
_CLAUSE_BREAK = re.compile(r"[;!?\n]|\.(?=\s|$)")

_RELATIVE_CHANGE = re.compile(
    r"\b(?:increas(?:e[sd]?|ing)|decreas(?:e[sd]?|ing)|"
    r"chang(?:e[sd]?|ing)|grow(?:s|ing|th)?|grew|"
    r"ris(?:e[sd]?|ing)|rose|fall(?:s|ing)?|fell|"
    r"drop(?:s|ped|ping)?)\b",
    re.IGNORECASE,
)
_RELATIVE_CUE = re.compile(
    r"\brelative(?:\s+(?:change|increase|decrease|growth|difference|terms?|comparison|to)\b"
    r"|(?=\s*(?:[,.;:)]|$)))"
    r"|\brelatively\b",
    re.IGNORECASE,
)
_TRAILING_RELATIVE = re.compile(
    r"^\s*(?:\(\s*)?(?:more|less|higher|lower)\b", re.IGNORECASE
)
_TRAILING_OF = re.compile(
    r"^\s*of\s+(?:the\s+)?(?:total|whole|base|baseline|population|sample|cohort|"
    r"original|previous|initial|value|mean|median|average|budget|pool|all)\b",
    re.IGNORECASE)
_RELATIVE_NUMBER_CHANGE = re.compile(
    r"\b\d+(?:\.\d+)?\s*%\s+(?:(?:relative|percentage|absolute)\s+)?"
    r"(?:increase|decrease|change|growth|rise|drop|gain|loss|improvement|reduction)\b",
    re.IGNORECASE)
_RELATIVE_PHRASE = re.compile(
    r"\brelative\s+(?:to|increase|decrease|change|growth|difference)\b", re.IGNORECASE)


def _is_bullet(text: str, start: int) -> bool:
    line_start = text.rfind("\n", 0, start) + 1
    return text[line_start:start].strip() in _BULLET_MARKS


def _touches_other_math(text: str, start: int, end: int) -> bool:
    before = text[text.rfind("\n", 0, start) + 1:start].rstrip()
    if before and before[-1] in _MATH_NEIGHBORS:
        if not (before[-1] in _BULLET_MARKS and _is_bullet(text, start)):
            return True
    after = text[end:].partition("\n")[0].lstrip()
    return bool(after and after[0] in _MATH_NEIGHBORS)


def _near_relative_claim(text: str, start: int, end: int) -> bool:
    before = re.split(r"[;!?\n]|\.(?=\s|$)", text[max(0, start - 80):start])[-1]
    after = _CLAUSE_BREAK.split(text[end:end + 80])[0]
    if _RELATIVE_CHANGE.search(after) or _RELATIVE_CUE.search(after):
        return True
    if _TRAILING_RELATIVE.match(after) or _TRAILING_OF.match(after):
        return True
    if _RELATIVE_CUE.search(before) or _RELATIVE_PHRASE.search(before):
        return True
    if _RELATIVE_NUMBER_CHANGE.search(before):
        return True
    return False


def _decimal(token: str) -> Decimal:
    return Decimal(token.replace(_MINUS, "-"))


def invalid_percent_sums(text: str) -> list[str]:
    """Return erroneous explicit percentage equations and percent-of statements."""
    from prose_math import percent_of_errors
    errors: list[str] = []
    for match in _EQUATION.finditer(text):
        start, end = match.span()
        if _touches_other_math(text, start, end):
            continue
        if _near_relative_claim(text, start, end):
            continue
        left = _decimal(match.group("a"))
        right = _decimal(match.group("b") or match.group("b2"))
        claimed = _decimal(match.group("c") or match.group("c2"))
        with localcontext() as context:
            context.prec = max(28, len(match.group()) + 2)
            actual = left + right if match.group("op") == "+" else left - right
        if actual != claimed:
            errors.append(match.group(0))
    errors.extend(percent_of_errors(text))
    return errors
