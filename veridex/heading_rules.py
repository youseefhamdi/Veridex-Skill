"""Recognize bibliography headings and normalize simple TeX headings.

Only textual normalization is performed; no TeX is executed.
"""

from __future__ import annotations

import re

_BIB_TITLES = frozenset(
    ("references", "literature cited", "bibliography", "works cited")
)

# Decimal hierarchy (1, 1.2, 1.2.3) or a Roman numeral.
_ROMAN = (
    r"(?=[IVXLCDM])M{0,4}(?:CM|CD|D?C{0,3})"
    r"(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})"
)
_NUMBER = rf"(?:\d+(?:\.\d+)*|{_ROMAN})"
_NUMBER_PREFIX_RE = re.compile(
    rf"(?:\(\s*{_NUMBER}\s*\)\s*|{_NUMBER}(?:[.):]\s*|\s+))",
    re.IGNORECASE,
)

_TEX_HEADING_RE = re.compile(
    r"\s*\\(?P<command>section|subsection)(?P<star>\*)?"
    r"\s*(?:\[[^\]]*\]\s*)?"
    r"\{(?P<title>[^{}]*)\}"
    r"(?:\s*\\label\s*\{[^{}]*\})*\s*"
)

_PERCENT_RE = re.compile(r"(\\+)%")
_MARKDOWN_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.*)$")
_MARKDOWN_CLOSING_RE = re.compile(r"[ \t]+#+[ \t]*$")
_TRAILING_LABELS_RE = re.compile(r"(?:\s*\\label\s*\{[^{}]*\})+\s*$")


def _unescape_percent(text: str) -> str:
    """Turn an escaped TeX percent (``\\%``) into a literal ``%``."""
    def replace(match: re.Match[str]) -> str:
        slashes = match.group(1)
        if len(slashes) % 2:
            return slashes[:-1] + "%"
        return match.group(0)

    return _PERCENT_RE.sub(replace, text)


def normalize_tex(line: str) -> str:
    """Map section/subsection commands to Markdown and unescape percentages.

    A leading short-title argument and trailing ``\\label{...}`` commands are
    accepted. Other TeX is left untouched.
    """
    text = _unescape_percent(line)
    match = _TEX_HEADING_RE.fullmatch(text)
    if match is None:
        return text

    level = "#" if match.group("command") == "section" else "##"
    title = match.group("title").strip()
    return f"{level} {title}"


def _markdown_content(text: str) -> str | None:
    match = _MARKDOWN_HEADING_RE.match(text)
    if match is None:
        return None
    return _MARKDOWN_CLOSING_RE.sub("", match.group(2)).strip()


def bibliography_heading(line: str) -> bool:
    """Return True iff *line* is a full-line English bibliography heading."""
    if not isinstance(line, str):
        return False

    text = normalize_tex(line).strip()
    if not text:
        return False

    content = _markdown_content(text)
    if content is None:
        content = text

    content = _TRAILING_LABELS_RE.sub("", content).strip()
    content = " ".join(content.split())
    if content.lower() in _BIB_TITLES:
        return True

    match = _NUMBER_PREFIX_RE.match(content)
    if match is None:
        return False
    return content[match.end():].strip().lower() in _BIB_TITLES
