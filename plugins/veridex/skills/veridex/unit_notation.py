"""Canonicalize unit notation without guessing unknown units."""
import re

_MICRO_SIGN = "\u00b5"
_GREEK_MU = "\u03bc"
_SUPERSCRIPTS = {"\u00b2": "^2", "\u00b3": "^3"}


def canonical_unit(text: str) -> str:
    """Return canonical unit text.

    Rules: micro sign -> Greek mu; superscript 2/3 -> ^2/^3;
    no whitespace around '/' or '^'; outer whitespace trimmed.
    Case and all other text are preserved verbatim.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    s = text.replace(_MICRO_SIGN, _GREEK_MU)
    for char, replacement in _SUPERSCRIPTS.items():
        s = s.replace(char, replacement)
    s = re.sub(r"\s*/\s*", "/", s)
    s = re.sub(r"\s*\^\s*", "^", s)
    return s.strip()
