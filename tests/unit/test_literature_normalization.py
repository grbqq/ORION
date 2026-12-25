from __future__ import annotations

import pytest

from orion_literature.models import Author, SearchPage, SourceMetadata
from orion_literature.normalization import (
    clean_text,
    normalize_doi,
    normalize_license,
    normalize_openalex_id,
    normalize_orcid,
    normalize_url,
    normalize_year,
    reconstruct_openalex_abstract,
    strip_markup,
    truncate,
)


def test_clean_text_collapses_whitespace_and_controls() -> None:
    assert clean_text("  A\n\t title\x00  with   spaces ") == "A title with spaces"
    assert clean_text(None) == ""


def test_truncate() -> None:
    assert truncate("short", 10) == "short"
    assert truncate("a long value", 8) == "a lon..."
    assert truncate("abcdef", 3) == "abc"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://doi.org/10.1000/ABC", "10.1000/abc"),
        ("http://dx.doi.org/10.1000/abc", "10.1000/abc"),
        ("doi:10.1000/abc", "10.1000/abc"),
        (" 10.1000/ABC ", "10.1000/abc"),
        ("not-a-doi", None),
        (None, None),
        ("10.1000/" + "x" * 300, None),
    ],
)
def test_normalize_doi(raw: object, expected: str | None) -> None:
    assert normalize_doi(raw) == expected


def test_normalize_orcid() -> None:
    assert normalize_orcid("https://orcid.org/0000-0002-1825-0097") == "0000-0002-1825-0097"
    assert normalize_orcid("0000-0002-1825-009X") == "0000-0002-1825-009X"
    assert normalize_orcid("0000-0002-1825-009") is None
    assert normalize_orcid(None) is None


def test_normalize_url_rejects_unsafe_schemes_and_credentials() -> None:
    assert normalize_url(" https://example.org/work ") == "https://example.org/work"
    assert normalize_url("http://example.org") == "http://example.org"
    assert normalize_url("ftp://example.org") is None
    assert normalize_url("https://user:pass@example.org") is None
    assert normalize_url("javascript:alert(1)") is None
    assert normalize_url("https://example.org/" + "a" * 2001) is None
    assert normalize_url(None) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (2024, 2024),
        (" 2020 ", 2020),
        (True, None),
        ("n.d.", None),
        (1400, None),
        (2200, None),
        (None, None),
    ],
)
def test_normalize_year(value: object, expected: int | None) -> None:
    assert normalize_year(value) == expected


def test_strip_markup_removes_jats_and_unescapes() -> None:
    raw = "<jats:p>Structured <jats:italic>evidence</jats:italic> &amp; reproducibility</jats:p>"
    assert strip_markup(raw) == "Structured evidence & reproducibility"
    assert strip_markup(None) == ""


def test_reconstruct_openalex_abstract() -> None:
    inverted = {
        "Evidence": [0],
        "grounded": [1],
        "research": [2, 4],
        "is": [3],
        "useful.": [5],
    }
    assert (
        reconstruct_openalex_abstract(inverted) == "Evidence grounded research is research useful."
    )
    assert reconstruct_openalex_abstract(None) is None
    assert reconstruct_openalex_abstract({}) is None
    assert reconstruct_openalex_abstract({"bad": [-2, "x"], "also": ["nope"]}) is None
    assert reconstruct_openalex_abstract({"bad": [True]}) is None


def test_normalize_openalex_id() -> None:
    assert normalize_openalex_id("https://openalex.org/W123") == "W123"
    assert normalize_openalex_id("W456") == "W456"
    assert normalize_openalex_id("x" * 65) is None
    assert normalize_openalex_id(None) is None


def test_normalize_license() -> None:
    assert normalize_license(" cc-by ") == "cc-by"
    assert normalize_license(None) is None
    assert len(normalize_license("x" * 500) or "") == 160


def test_source_metadata_validation() -> None:
    metadata = SourceMetadata(
        provider="openalex",
        title="A title",
        authors=[Author(name="Ada Lovelace", orcid="0000-0002-1825-0097")],
        publication_year=2024,
        doi="10.1000/abc",
    )
    assert metadata.provider == "openalex"
    with pytest.raises(ValueError):
        SourceMetadata(provider="openalex", title="   ")
    with pytest.raises(ValueError):
        SourceMetadata(provider="   ", title="x")
    with pytest.raises(ValueError):
        SourceMetadata(provider="openalex", title="x", publication_year=1200)
    with pytest.raises(ValueError):
        Author(name="")


def test_search_page_defaults() -> None:
    page = SearchPage(provider="openalex", sources=[])
    assert page.total_available is None
    assert page.warnings == []
