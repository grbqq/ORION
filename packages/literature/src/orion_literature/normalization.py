"""Normalisation helpers for external bibliographic metadata.

These functions are deliberately conservative: malformed identifiers are dropped,
URLs are restricted to http(s), and text is presentational data only.
"""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import urlsplit

_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_ORCID_RE = re.compile(r"^(\d{4}-\d{4}-\d{4}-\d{3}[\dX])$")
_ORCID_PREFIX_RE = re.compile(r"^https?://orcid\.org/", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value: Any) -> str:
    """Collapse whitespace and strip control characters; never interpret markup."""

    if not isinstance(value, str):
        return ""
    without_controls = _CONTROL_RE.sub(" ", value)
    return " ".join(without_controls.split())


def truncate(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    if limit <= 3:
        return value[:limit]
    return f"{value[: limit - 3].rstrip()}..."


def normalize_doi(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped:
        return None
    stripped = _DOI_PREFIX_RE.sub("", stripped).strip().lower()
    if not _DOI_RE.match(stripped):
        return None
    if len(stripped) > 255:
        return None
    return stripped


def normalize_orcid(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = _ORCID_PREFIX_RE.sub("", value.strip()).rstrip("/").upper()
    if not stripped:
        return None
    match = _ORCID_RE.match(stripped)
    return match.group(1) if match else None


def normalize_url(value: Any) -> str | None:
    """Return a length-bounded public http(s) URL, or None."""

    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped or len(stripped) > 2_000:
        return None
    parts = urlsplit(stripped)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    return stripped


def normalize_year(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        year = value
    elif isinstance(value, str) and value.strip().isdigit():
        year = int(value.strip())
    else:
        return None
    if 1500 <= year <= 2100:
        return year
    return None


def strip_markup(value: Any) -> str:
    """Convert JATS/HTML-ish markup to plain text for an abstract."""

    if not isinstance(value, str):
        return ""
    unescaped = html.unescape(value)
    without_tags = _TAG_RE.sub(" ", unescaped)
    return clean_text(without_tags)


def reconstruct_openalex_abstract(inverted_index: Any) -> str | None:
    """Rebuild an abstract from OpenAlex's word -> positions inverted index."""

    if not isinstance(inverted_index, dict) or not inverted_index:
        return None
    positioned: list[tuple[int, str]] = []
    for raw_word, raw_positions in inverted_index.items():
        if not isinstance(raw_word, str) or not isinstance(raw_positions, list):
            continue
        word = clean_text(raw_word)
        if not word:
            continue
        for position in raw_positions:
            if isinstance(position, bool) or not isinstance(position, int) or position < 0:
                continue
            if position > 200_000:
                continue
            positioned.append((position, word))
    if not positioned:
        return None
    positioned.sort(key=lambda item: item[0])
    text = clean_text(" ".join(word for _, word in positioned))
    return truncate(text, 50_000) if text else None


def normalize_openalex_id(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped:
        return None
    for prefix in ("https://openalex.org/", "http://openalex.org/"):
        if stripped.startswith(prefix):
            stripped = stripped[len(prefix) :]
            break
    if not stripped or len(stripped) > 64:
        return None
    return stripped


def normalize_license(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = clean_text(value)
    return truncate(cleaned, 160) if cleaned else None
