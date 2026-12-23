"""Compare bibliographic reference metadata field by field.

Each field is evaluated independently:
* ``"matched"``  - both sides contain usable equivalent values
* ``"conflict"`` - both sides contain usable values that do not agree
* ``"unknown"``  - a value is missing, malformed, or too partial to compare

A matching DOI never overrides the comparison of other fields.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Mapping
from urllib.parse import unquote

UNKNOWN = "unknown"
MATCHED = "matched"
CONFLICT = "conflict"
_FIELDS = (
    "doi", "title", "year", "authors", "version",
    "volume", "issue", "pages", "article_number", "journal",
)

_DOI_PREFIX_RE = re.compile(
    r"^(?:doi:\s*|https?://(?:dx\.|www\.)?doi\.org/|(?:dx\.|www\.)?doi\.org/)",
    re.IGNORECASE,
)
_DOI_RE = re.compile(r"10\.[0-9]{4,9}/\S+")
_APOSTROPHE_RE = re.compile(r"['\u2018\u2019`\u00b4]")
_SEPARATOR_RE = re.compile(r"[_\W]+", re.UNICODE)
_YEAR_RE = re.compile(r"[0-9]{4}")
_TRANSLITERATION = str.maketrans(
    {
        "ø": "o",
        "đ": "d",
        "ð": "d",
        "ł": "l",
        "æ": "ae",
        "œ": "oe",
        "þ": "th",
        "ı": "i",
    }
)


def _lookup(mapping: Mapping, *keys: str) -> object:
    """Return the first present, non-blank value among aliases."""
    for key in keys:
        if key not in mapping:
            continue
        value = mapping[key]
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        return value
    return None


def _normalize_text(value: object) -> str | None:
    """Casefold, strip accents, remove punctuation, and collapse whitespace."""
    if not isinstance(value, str):
        return None
    text = value.casefold().translate(_TRANSLITERATION)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = _APOSTROPHE_RE.sub("", text)
    text = _SEPARATOR_RE.sub(" ", text)
    text = " ".join(text.split())
    return text or None


def _normalize_doi(value: object) -> str | None:
    """Normalize a DOI URL, prefix, and case; return None if malformed."""
    if not isinstance(value, str):
        return None
    text = unquote(value.strip())
    while True:
        stripped = _DOI_PREFIX_RE.sub("", text, count=1).strip()
        if stripped == text:
            break
        text = stripped
    text = text.casefold()
    return text if _DOI_RE.fullmatch(text) else None


def _normalize_year(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip()
    else:
        return None
    if not _YEAR_RE.fullmatch(text):
        return None
    return int(text)


def _normalize_version(value: object) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value
    elif isinstance(value, int):
        text = str(value)
    elif isinstance(value, float):
        if not math.isfinite(value):
            return None
        text = str(value)
    else:
        return None
    text = " ".join(text.split()).casefold()
    return text or None


def _normalize_author(entry: object) -> tuple[str, str | None] | None:
    """Return (family, full name or None); None means malformed."""
    if isinstance(entry, Mapping):
        family = _normalize_text(entry.get("family"))
        if family is None:
            return None
        given_value = entry.get("given")
        if given_value is not None and not isinstance(given_value, str):
            return None
        given = _normalize_text(given_value)
        full = f"{given} {family}" if given is not None else None
        return family, full

    if not isinstance(entry, str):
        return None

    if "," in entry:
        family_part, given_part = entry.split(",", 1)
        family = _normalize_text(family_part)
        given = _normalize_text(given_part)
        if family is None:
            return None
        full = f"{given} {family}" if given is not None else None
        return family, full

    normalized = _normalize_text(entry)
    if normalized is None:
        return None
    parts = normalized.split(" ")
    family = parts[-1]
    full = normalized if len(parts) > 1 else None
    return family, full


def _normalize_authors(value: object) -> list[tuple[str, str | None]] | None:
    if not isinstance(value, (list, tuple)) or not value:
        return None
    authors = []
    for entry in value:
        author = _normalize_author(entry)
        if author is None:
            return None
        authors.append(author)
    return authors


def _author_pair_matches(
    left: tuple[str, str | None],
    right: tuple[str, str | None],
) -> bool:
    left_family, left_full = left
    right_family, right_full = right

    if left_full is not None and right_full is not None:
        return left_full == right_full
    if left_full is None and right_full is None:
        return left_family == right_family

    full, family = (
        (left_full, right_family)
        if left_full is not None
        else (right_full, left_family)
    )
    return full == family or full.endswith(" " + family)


def _authors_match(
    left: list[tuple[str, str | None]],
    right: list[tuple[str, str | None]],
) -> bool:
    if len(left) != len(right):
        return False
    return all(
        _author_pair_matches(a, b) for a, b in zip(left, right)
    )




def _normalize_token(value: object) -> str | None:
    """Normalize short identifiers such as volume, issue, or article number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        value = str(value)
    if not isinstance(value, str):
        return None
    text = " ".join(value.split()).casefold()
    if text.isdigit():
        text = str(int(text))
    return text or None


def _normalize_pages(value: object) -> str | None:
    """Normalize page ranges while retaining article-number digits/letters."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        value = str(value)
    if not isinstance(value, str):
        return None
    text = " ".join(value.split()).casefold()
    text = re.sub(r"^(?:pp?\.?|pages?)\s*", "", text)
    text = text.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    text = re.sub(r"\s*-\s*", "-", text)
    text = re.sub(r"\s+", "", text)
    return text or None


def _normalize_container(value: object) -> str | None:
    """Normalize a journal/container title, accepting Crossref-style lists."""
    if isinstance(value, (list, tuple)):
        if not value or not all(isinstance(item, str) for item in value):
            return None
        value = " ".join(value)
    return _normalize_text(value)


def _compare(left: object, right: object, normalize, equivalent=None) -> str:
    normalized_left = normalize(left)
    normalized_right = normalize(right)
    if normalized_left is None or normalized_right is None:
        return UNKNOWN
    if equivalent is not None:
        same = equivalent(normalized_left, normalized_right)
    else:
        same = normalized_left == normalized_right
    return MATCHED if same else CONFLICT


def compare_reference(expected: object, observed: object) -> dict[str, str]:
    """Compare expected and observed reference metadata independently per field.

    Both arguments should be mappings. Non-mappings, missing fields, empty
    values, and malformed values produce ``"unknown"`` for the affected field.
    """
    result = {field: UNKNOWN for field in _FIELDS}
    if not isinstance(expected, Mapping) or not isinstance(observed, Mapping):
        return result

    result["doi"] = _compare(
        _lookup(expected, "doi", "DOI"),
        _lookup(observed, "doi", "DOI"),
        _normalize_doi,
    )
    result["title"] = _compare(
        _lookup(expected, "title"),
        _lookup(observed, "title"),
        _normalize_text,
    )
    result["year"] = _compare(
        _lookup(expected, "year"),
        _lookup(observed, "year"),
        _normalize_year,
    )
    result["authors"] = _compare(
        _lookup(expected, "authors"),
        _lookup(observed, "authors"),
        _normalize_authors,
        _authors_match,
    )
    result["version"] = _compare(
        _lookup(expected, "version"),
        _lookup(observed, "version"),
        _normalize_version,
    )
    result["volume"] = _compare(
        _lookup(expected, "volume"),
        _lookup(observed, "volume"),
        _normalize_token,
    )
    result["issue"] = _compare(
        _lookup(expected, "issue"),
        _lookup(observed, "issue"),
        _normalize_token,
    )
    result["pages"] = _compare(
        _lookup(expected, "pages", "page"),
        _lookup(observed, "pages", "page"),
        _normalize_pages,
    )
    result["article_number"] = _compare(
        _lookup(expected, "article_number", "article-number", "articleNumber"),
        _lookup(observed, "article_number", "article-number", "articleNumber"),
        _normalize_token,
    )
    result["journal"] = _compare(
        _lookup(expected, "journal", "container-title", "container_title", "journal-title", "journal_title"),
        _lookup(observed, "journal", "container-title", "container_title", "journal-title", "journal_title"),
        _normalize_container,
    )
    return result
