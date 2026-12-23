"""Verdicts for anchored, literal area equations."""

from decimal import Decimal, localcontext
import re

_NUMBER = r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)"
_UNIT = r"(?:mm|cm|m|km)"
_EQUATION = re.compile(
    rf"\s*({_NUMBER})\s*({_UNIT})\s*(?:×|\*)\s*"
    rf"({_NUMBER})\s*({_UNIT})\s*=\s*"
    rf"({_NUMBER})\s*({_UNIT})(\^2|²)?\s*"
)
_TO_METRES = {
    "mm": Decimal("0.001"),
    "cm": Decimal("0.01"),
    "m": Decimal("1"),
    "km": Decimal("1000"),
}


def area_verdict(text: str) -> bool | None:
    """Return True/False for a supported area equation, otherwise None."""
    if not isinstance(text, str):
        return None

    match = _EQUATION.fullmatch(text)
    if match is None:
        return None

    a_text, a_unit, b_text, b_unit, area_text, area_unit, squared = match.groups()
    if squared is None:
        return False  # A linear right-hand side is not an area.

    numbers = (a_text, b_text, area_text)
    with localcontext() as ctx:
        ctx.prec = max(28, sum(map(len, numbers)) + 10)
        a, b, area = (Decimal(number) for number in numbers)
        lhs = a * _TO_METRES[a_unit] * b * _TO_METRES[b_unit]
        rhs = area * _TO_METRES[area_unit] * _TO_METRES[area_unit]
        return lhs == rhs
