from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import pytest

from orion_core.errors import DomainValidationError
from orion_literature.clients.crossref import CrossrefClient
from orion_literature.clients.openalex import OpenAlexClient
from orion_literature.errors import LiteratureProviderError


class SleepRecorder:
    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)


def _openalex_record(**overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "id": "https://openalex.org/W123456",
        "doi": "https://doi.org/10.1000/ABC",
        "title": "Evidence-Grounded Research",
        "publication_year": 2024,
        "authorships": [
            {
                "author": {
                    "display_name": "Ada Lovelace",
                    "orcid": "https://orcid.org/0000-0002-1825-0097",
                }
            },
            {"author": {"display_name": "Grace Hopper"}},
        ],
        "primary_location": {
            "landing_page_url": "https://example.org/work",
            "pdf_url": None,
            "license": "cc-by",
            "source": {"display_name": "Journal of Tests"},
        },
        "best_oa_location": {"pdf_url": "https://example.org/work.pdf", "license": "cc-by"},
        "open_access": {"is_oa": True, "oa_status": "gold"},
        "abstract_inverted_index": {
            "Evidence": [0],
            "grounded": [1],
            "research": [2],
        },
        "type": "article",
        "cited_by_count": 12,
        "ids": {"openalex": "https://openalex.org/W123456"},
    }
    record.update(overrides)
    return record


def _crossref_item(**overrides: Any) -> dict[str, Any]:
    item: dict[str, Any] = {
        "DOI": "10.1000/ABC",
        "title": ["Crossref Title"],
        "author": [
            {
                "given": "Grace",
                "family": "Hopper",
                "ORCID": "https://orcid.org/0000-0002-1825-0097",
            }
        ],
        "published-print": {"date-parts": [[2023, 5, 1]]},
        "issued": {"date-parts": [[2022, 1, 1]]},
        "container-title": ["Journal of Crossref"],
        "URL": "https://example.org/crossref-work",
        "abstract": "<jats:p>An <jats:italic>abstract</jats:italic> &amp; text</jats:p>",
        "license": [{"URL": "https://creativecommons.org/licenses/by/4.0/"}],
        "type": "journal-article",
        "is-referenced-by-count": 5,
        "publisher": "Test Press",
    }
    item.update(overrides)
    return item


def _client_with(
    client_cls: type[Any],
    handler: Callable[[httpx.Request], httpx.Response],
    **kwargs: Any,
) -> tuple[Any, httpx.AsyncClient]:
    transport = httpx.MockTransport(handler)
    async_client = httpx.AsyncClient(transport=transport)
    client = client_cls(
        http_client=async_client,
        sleep=SleepRecorder(),
        rate_limit_interval_seconds=0.0,
        **kwargs,
    )
    return client, async_client


@pytest.mark.asyncio
async def test_openalex_search_normalises_and_sends_polite_params() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "meta": {"count": 100},
                "results": [_openalex_record(), {"id": "no-title"}],
            },
        )

    client, async_client = _client_with(
        OpenAlexClient,
        handler,
        contact_email="research@example.test",
        timeout_seconds=10.0,
    )
    async with async_client:
        page = await client.search("evidence grounded research", 5, year_from=2020, year_to=2024)
        await client.aclose()

    assert page.provider == "openalex"
    assert page.total_available == 100
    assert len(page.sources) == 1
    assert page.warnings and "without usable metadata" in page.warnings[0]
    source = page.sources[0]
    assert source.provider == "openalex"
    assert source.title == "Evidence-Grounded Research"
    assert source.doi == "10.1000/abc"
    assert source.openalex_id == "W123456"
    assert source.publication_year == 2024
    assert source.venue == "Journal of Tests"
    assert source.abstract == "Evidence grounded research"
    assert source.url == "https://example.org/work"
    assert source.pdf_url == "https://example.org/work.pdf"
    assert source.license == "cc-by"
    assert [author.name for author in source.authors] == ["Ada Lovelace", "Grace Hopper"]
    assert source.authors[0].orcid == "0000-0002-1825-0097"
    assert source.source_metadata["cited_by_count"] == 12
    assert source.source_metadata["is_open_access"] is True
    assert source.source_metadata["open_access_status"] == "gold"

    request = captured[0]
    assert str(request.url).startswith("https://api.openalex.org/works?")
    query = request.url.params
    assert query["search"] == "evidence grounded research"
    assert query["per-page"] == "5"
    assert query["mailto"] == "research@example.test"
    assert query["filter"] == "from_publication_date:2020-01-01,to_publication_date:2024-12-31"
    assert "abstract_inverted_index" in query["select"]
    assert request.headers["user-agent"].startswith("ORION/")
    assert "mailto:research@example.test" in request.headers["user-agent"]


@pytest.mark.asyncio
async def test_openalex_handles_missing_fields_and_invalid_payload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "meta": {},
                "results": [
                    {"id": "https://openalex.org/W1", "title": "Minimal", "doi": "bad"},
                ],
            },
        )

    client, async_client = _client_with(OpenAlexClient, handler)
    async with async_client:
        page = await client.search("minimal", 1)
        assert page.sources[0].doi is None
        assert page.sources[0].abstract is None
        assert page.sources[0].authors == []
        assert page.total_available is None

    def invalid(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": "not-a-list", "meta": {}})

    client, async_client = _client_with(OpenAlexClient, invalid)
    async with async_client:
        with pytest.raises(LiteratureProviderError) as exc_info:
            await client.search("minimal", 1)
    assert exc_info.value.details["reason"] == "invalid_response"


@pytest.mark.asyncio
async def test_openalex_get_by_doi_and_not_found() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        if "missing" in str(request.url):
            return httpx.Response(404, json={"error": "not found"})
        return httpx.Response(200, json=_openalex_record())

    client, async_client = _client_with(OpenAlexClient, handler)
    async with async_client:
        found = await client.get_by_doi("https://doi.org/10.1000/ABC")
        missing = await client.get_by_doi("10.1000/missing")
        invalid = await client.get_by_doi("not-a-doi")
    assert found is not None
    assert found.doi == "10.1000/abc"
    assert missing is None
    assert invalid is None
    assert "/works/https://doi.org/10.1000/abc" in str(captured[0].url)


@pytest.mark.asyncio
async def test_crossref_search_normalises_and_sends_params() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "status": "ok",
                "message": {
                    "total-results": 250,
                    "items": [
                        _crossref_item(),
                        _crossref_item(DOI="10.1000/NO-TITLE", title=[]),
                    ],
                },
            },
        )

    client, async_client = _client_with(
        CrossrefClient, handler, contact_email="research@example.test"
    )
    async with async_client:
        page = await client.search("crossref query", 7, year_from=2021, year_to=2023)
        await client.aclose()

    assert page.provider == "crossref"
    assert page.total_available == 250
    assert len(page.sources) == 1
    assert page.warnings and "without usable metadata" in page.warnings[0]
    source = page.sources[0]
    assert source.provider == "crossref"
    assert source.title == "Crossref Title"
    assert source.doi == "10.1000/abc"
    assert source.publication_year == 2023  # published-print takes precedence over issued
    assert source.venue == "Journal of Crossref"
    assert source.abstract == "An abstract & text"
    assert source.license == "https://creativecommons.org/licenses/by/4.0/"
    assert source.url == "https://example.org/crossref-work"
    assert source.pdf_url is None
    assert source.crossref_id is None
    assert source.authors[0].name == "Grace Hopper"
    assert source.authors[0].orcid == "0000-0002-1825-0097"
    assert source.source_metadata["publisher"] == "Test Press"
    assert source.source_metadata["cited_by_count"] == 5

    request = captured[0]
    query = request.url.params
    assert str(request.url).startswith("https://api.crossref.org/works?")
    assert query["query.bibliographic"] == "crossref query"
    assert query["rows"] == "7"
    assert query["mailto"] == "research@example.test"
    assert query["filter"] == "from-pub-date:2021-01-01,until-pub-date:2023-12-31"
    assert "DOI" in query["select"]


@pytest.mark.asyncio
async def test_crossref_fallbacks_and_invalid_payload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "items": [
                        _crossref_item(
                            **{
                                "published-print": None,
                                "published-online": None,
                                "issued": {"date-parts": [[2020]]},
                                "author": [{"name": "Consortium"}],
                                "abstract": None,
                                "URL": "javascript:alert(1)",
                                "DOI": "10.1000/NOURL",
                            }
                        )
                    ]
                }
            },
        )

    client, async_client = _client_with(CrossrefClient, handler)
    async with async_client:
        page = await client.search("fallback", 1)
    source = page.sources[0]
    assert source.publication_year == 2020
    assert source.authors[0].name == "Consortium"
    assert source.abstract is None
    assert source.url == "https://doi.org/10.1000/nourl"

    def invalid(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"items": "bad"}})

    client, async_client = _client_with(CrossrefClient, invalid)
    async with async_client:
        with pytest.raises(LiteratureProviderError) as exc_info:
            await client.search("x", 1)
    assert exc_info.value.details["reason"] == "invalid_response"


@pytest.mark.asyncio
async def test_crossref_get_by_doi() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        if "missing" in str(request.url):
            return httpx.Response(404, json={"status": "not-found"})
        return httpx.Response(200, json={"status": "ok", "message": _crossref_item()})

    client, async_client = _client_with(CrossrefClient, handler)
    async with async_client:
        found = await client.get_by_doi("10.1000/abc")
        missing = await client.get_by_doi("10.1000/missing")
    assert found is not None and found.doi == "10.1000/abc"
    assert missing is None
    assert "/works/10.1000/abc" in str(captured[0].url)


@pytest.mark.asyncio
async def test_clients_validate_search_input() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [], "meta": {"count": 0}})

    for client_cls in (OpenAlexClient, CrossrefClient):
        client, async_client = _client_with(client_cls, handler)
        async with async_client:
            with pytest.raises(DomainValidationError):
                await client.search("   ", 1)
            with pytest.raises(DomainValidationError):
                await client.search("query", 0)
            with pytest.raises(DomainValidationError):
                await client.search("query", 51)
