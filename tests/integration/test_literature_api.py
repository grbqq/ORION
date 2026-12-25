from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from orion_core.domain.enums import (
    ClaimOrigin,
    ClaimType,
    EvidenceDirection,
    EvidenceType,
    VerificationMethod,
)
from orion_core.errors import DomainValidationError
from orion_infrastructure.database.models import Source
from orion_literature.cache import SearchCache
from orion_literature.clients.base import LiteratureClient
from orion_literature.errors import LiteratureProviderError
from orion_literature.models import Author, SearchPage, SourceMetadata
from orion_literature.schemas import SourceSearchRequest
from orion_literature.service import LiteratureService
from orion_research.auth import BootstrapResult


class FakeLiteratureClient(LiteratureClient):
    provider_name = "openalex"

    def __init__(
        self,
        provider_name: str = "openalex",
        *,
        sources: list[SourceMetadata] | None = None,
        error: LiteratureProviderError | None = None,
        total: int | None = None,
    ) -> None:
        self.provider_name = provider_name
        self._sources = sources or []
        self._error = error
        self.total = total
        self.calls: list[dict[str, Any]] = []
        self.closed = False

    async def search(
        self,
        query: str,
        limit: int,
        *,
        year_from: int | None = None,
        year_to: int | None = None,
    ) -> SearchPage:
        self.calls.append(
            {"query": query, "limit": limit, "year_from": year_from, "year_to": year_to}
        )
        if self._error is not None:
            raise self._error
        return SearchPage(
            provider=self.provider_name,
            sources=[source.model_copy(deep=True) for source in self._sources[:limit]],
            total_available=self.total,
        )

    async def get_by_doi(self, doi: str) -> SourceMetadata | None:
        return None

    async def aclose(self) -> None:
        self.closed = True


def _source(
    *,
    provider: str = "openalex",
    title: str = "Evidence-Grounded Research",
    doi: str | None = "10.1000/alpha",
    authors: list[Author] | None = None,
    openalex_id: str | None = "W1",
    **kwargs: Any,
) -> SourceMetadata:
    fields: dict[str, Any] = {
        "provider": provider,
        "title": title,
        "doi": doi,
        "authors": authors
        if authors is not None
        else [Author(name="Ada Lovelace", orcid="0000-0002-1825-0097")],
        "publication_year": 2024,
        "venue": "Journal of Tests",
        "abstract": "Evidence grounded research is research useful.",
        "openalex_id": openalex_id,
        "url": "https://example.org/work",
        "source_metadata": {"source": provider},
    }
    fields.update(kwargs)
    return SourceMetadata(**fields)


def _install(
    client: TestClient,
    *,
    openalex: FakeLiteratureClient | None = None,
    crossref: FakeLiteratureClient | None = None,
    cache: SearchCache | None = None,
) -> LiteratureService:
    service = LiteratureService(
        {
            "openalex": openalex or FakeLiteratureClient("openalex", sources=[_source()], total=10),
            "crossref": crossref or FakeLiteratureClient("crossref", sources=[]),
        },
        cache=cache or SearchCache(ttl_seconds=60.0),
    )
    client.app.state.literature_service = service
    return service


def _create_research(
    client: TestClient, headers: dict[str, str], *, title: str = "Literature test"
) -> dict:
    project_response = client.post("/api/v1/projects", headers=headers, json={"title": title})
    assert project_response.status_code == 201
    project = project_response.json()
    research_response = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=headers,
        json={
            "question": "Does evidence-grounded research improve reproducibility?",
            "objectives": ["Collect metadata"],
        },
    )
    assert research_response.status_code == 201
    return research_response.json()


def test_search_stores_sources_and_records_event(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research = _create_research(client, auth_headers)
    openalex = FakeLiteratureClient("openalex", sources=[_source()], total=42)
    crossref = FakeLiteratureClient(
        "crossref",
        sources=[
            _source(
                provider="crossref",
                title="A Crossref Work",
                doi="10.1000/beta",
                openalex_id=None,
                url="https://example.org/crossref",
            )
        ],
        total=7,
    )
    _install(client, openalex=openalex, crossref=crossref)

    response = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json={"query": "evidence grounded research", "limit": 5},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["providers_requested"] == ["openalex", "crossref"]
    assert body["providers_succeeded"] == ["openalex", "crossref"]
    assert body["providers_failed"] == []
    assert body["new_sources"] == 2
    assert body["existing_sources"] == 0
    assert body["cache_hits"] == 0
    assert body["provider_totals"] == {"openalex": 42, "crossref": 7}
    assert len(body["items"]) == 2
    first = body["items"][0]
    assert first["title"] == "Evidence-Grounded Research"
    assert first["doi"] == "10.1000/alpha"
    assert first["verification_status"] == "UNVERIFIED"
    assert first["authors"][0]["name"] == "Ada Lovelace"
    assert first["source_metadata"]["providers"] == ["openalex"]
    assert body["warnings"] == []
    assert len(openalex.calls) == 1
    assert openalex.calls[0] == {
        "query": "evidence grounded research",
        "limit": 5,
        "year_from": None,
        "year_to": None,
    }

    listing = client.get(f"/api/v1/research/{research['id']}/sources", headers=auth_headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 2

    events = client.get(f"/api/v1/research/{research['id']}/events", headers=auth_headers).json()[
        "items"
    ]
    search_events = [event for event in events if event["event_type"] == "sources_searched"]
    assert len(search_events) == 1
    payload = search_events[0]["payload"]
    assert payload["query"] == "evidence grounded research"
    assert payload["new_sources"] == 2
    assert payload["providers_succeeded"] == ["openalex", "crossref"]
    assert search_events[0]["actor"] == "user"


def test_cross_provider_duplicates_merge_and_second_search_reuses_existing(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    research = _create_research(client, auth_headers)
    openalex = FakeLiteratureClient(
        "openalex",
        sources=[_source(title="Primary title", openalex_id="W9")],
    )
    crossref = FakeLiteratureClient(
        "crossref",
        sources=[
            _source(
                provider="crossref",
                title="Secondary title",
                openalex_id=None,
                venue="Secondary venue",
                source_metadata={"source": "crossref"},
            )
        ],
    )
    service = _install(client, openalex=openalex, crossref=crossref)
    request_payload = {"query": "duplicate study", "limit": 5}

    first = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json=request_payload,
    )
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["new_sources"] == 1
    assert first_body["existing_sources"] == 0
    assert len(first_body["items"]) == 1
    item = first_body["items"][0]
    assert item["title"] == "Primary title"
    assert item["source_metadata"]["providers"] == ["openalex", "crossref"]
    assert set(item["source_metadata"]["provider_records"]) == {"openalex", "crossref"}
    assert item["openalex_id"] == "W9"
    assert item["venue"] == "Journal of Tests"

    # Cached repeat: no new provider calls; sources are reused.
    second = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json=request_payload,
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["cache_hits"] == 2
    assert second_body["new_sources"] == 0
    assert second_body["existing_sources"] == 1
    assert len(openalex.calls) == 1
    assert len(crossref.calls) == 1

    # Bypass the cache: persistence deduplication still prevents a second row.
    service.cache.clear()
    third = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json=request_payload,
    )
    assert third.status_code == 200
    third_body = third.json()
    assert third_body["cache_hits"] == 0
    assert third_body["new_sources"] == 0
    assert third_body["existing_sources"] == 1
    assert len(openalex.calls) == 2
    assert len(crossref.calls) == 2

    listing = client.get(f"/api/v1/research/{research['id']}/sources", headers=auth_headers)
    assert listing.json()["total"] == 1


def test_partial_provider_failure_is_reported_not_hidden(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    research = _create_research(client, auth_headers)
    failing = FakeLiteratureClient(
        "openalex",
        error=LiteratureProviderError(
            "The literature provider rate limit was exceeded.",
            provider="openalex",
            reason="rate_limited",
        ),
    )
    _install(
        client,
        openalex=failing,
        crossref=FakeLiteratureClient(
            "crossref",
            sources=[_source(provider="crossref", openalex_id=None, doi="10.1000/gamma")],
        ),
    )
    response = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json={"query": "partial failure"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["providers_succeeded"] == ["crossref"]
    assert body["providers_failed"] == [
        {
            "provider": "openalex",
            "code": "rate_limited",
            "message": "The literature provider rate limit was exceeded.",
        }
    ]
    assert any("openalex:" in warning for warning in body["warnings"])
    assert body["new_sources"] == 1


def test_all_providers_failing_returns_502_and_records_event(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    research = _create_research(client, auth_headers)
    openalex = FakeLiteratureClient(
        "openalex",
        error=LiteratureProviderError(
            "OpenAlex is down.", provider="openalex", reason="unavailable"
        ),
    )
    crossref = FakeLiteratureClient(
        "crossref",
        error=LiteratureProviderError(
            "Crossref is down.", provider="crossref", reason="unavailable"
        ),
    )
    _install(client, openalex=openalex, crossref=crossref)

    response = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json={"query": "no provider works"},
    )
    assert response.status_code == 502
    error = response.json()["error"]
    assert error["code"] == "literature_search_failed"
    assert len(error["details"]["providers_failed"]) == 2
    assert "OpenAlex is down." in response.text

    listing = client.get(f"/api/v1/research/{research['id']}/sources", headers=auth_headers)
    assert listing.json()["total"] == 0
    events = client.get(f"/api/v1/research/{research['id']}/events", headers=auth_headers).json()[
        "items"
    ]
    assert any(event["event_type"] == "sources_search_failed" for event in events)


def test_search_validation_authentication_and_workspace_isolation(
    client: TestClient,
    auth_headers: dict[str, str],
    workspace_factory: Callable[..., BootstrapResult],
) -> None:
    research = _create_research(client, auth_headers)
    service = _install(client)
    url = f"/api/v1/research/{research['id']}/sources/search"

    no_auth = client.post(url, json={"query": "valid query"})
    assert no_auth.status_code == 401

    short_query = client.post(url, headers=auth_headers, json={"query": "ab"})
    assert short_query.status_code == 422
    bad_limit = client.post(url, headers=auth_headers, json={"query": "valid query", "limit": 26})
    assert bad_limit.status_code == 422
    unknown_provider = client.post(
        url, headers=auth_headers, json={"query": "valid query", "providers": ["scopus"]}
    )
    assert unknown_provider.status_code == 422
    bad_years = client.post(
        url,
        headers=auth_headers,
        json={"query": "valid query", "year_from": 2024, "year_to": 2020},
    )
    assert bad_years.status_code == 422

    other = workspace_factory(workspace_name="Other Literature", email="lit-other@example.test")
    other_headers = {"Authorization": f"Bearer {other.api_key}"}
    cross = client.post(url, headers=other_headers, json={"query": "valid query"})
    assert cross.status_code == 404
    assert cross.json()["error"]["code"] == "not_found"
    assert len(service.clients["openalex"].calls) == 0  # type: ignore[union-attr]


def test_source_listing_filtering_and_source_detail_citations(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research = _create_research(client, auth_headers)
    _install(
        client,
        openalex=FakeLiteratureClient(
            "openalex",
            sources=[
                _source(title="Alpha Study", doi="10.1000/alpha", openalex_id="W1"),
                _source(title="Beta Study", doi="10.1000/beta", openalex_id="W2"),
            ],
        ),
    )
    searched = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json={"query": "study", "limit": 5},
    )
    assert searched.status_code == 200
    items = searched.json()["items"]

    filtered = client.get(
        f"/api/v1/research/{research['id']}/sources?q=alpha&limit=1", headers=auth_headers
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["title"] == "Alpha Study"
    paged = client.get(
        f"/api/v1/research/{research['id']}/sources?limit=1&offset=1", headers=auth_headers
    )
    assert paged.json()["total"] == 2
    assert len(paged.json()["items"]) == 1

    source_id = items[0]["id"]
    detail = client.get(f"/api/v1/sources/{source_id}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["id"] == source_id
    assert detail.json()["citations"] == []

    # Create a claim/citation/evidence through services (workflow will do this later).
    from orion_literature import evidence as evidence_service

    workspace_id = uuid.UUID(bootstrap.workspace_id)
    session = client.app.state.database.session()
    try:
        claim = evidence_service.create_claim(
            session,
            workspace_id=workspace_id,
            research_id=uuid.UUID(research["id"]),
            statement="Alpha Study reports a useful result.",
            claim_type=ClaimType.FINDING,
            origin=ClaimOrigin.MODEL_GENERATED,
            actor="test",
        )
        citation = evidence_service.add_citation(
            session,
            workspace_id=workspace_id,
            claim_id=claim.id,
            source_id=uuid.UUID(source_id),
            locator="Abstract",
            quoted_text="Evidence grounded research is research useful.",
            actor="test",
        )
        evidence_service.add_evidence_record(
            session,
            workspace_id=workspace_id,
            claim_id=claim.id,
            citation_id=citation.id,
            evidence_type=EvidenceType.ABSTRACT_EXCERPT,
            verification_method=VerificationMethod.DETERMINISTIC,
            excerpt="Evidence grounded research is research useful.",
            direction=EvidenceDirection.UNASSESSED,
        )
    finally:
        session.close()

    detail_after = client.get(f"/api/v1/sources/{source_id}", headers=auth_headers)
    assert detail_after.status_code == 200
    citations = detail_after.json()["citations"]
    assert len(citations) == 1
    assert citations[0]["claim_statement"] == "Alpha Study reports a useful result."
    assert citations[0]["claim_support_status"] == "EVIDENCE_LINKED"
    assert citations[0]["citation_verification_status"] == "UNVERIFIED"


def test_claim_and_evidence_read_routes(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research = _create_research(client, auth_headers)
    _install(
        client,
        openalex=FakeLiteratureClient(
            "openalex", sources=[_source(title="Alpha Study", doi="10.1000/alpha")]
        ),
    )
    searched = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json={"query": "evidence"},
    )
    source_id = searched.json()["items"][0]["id"]
    workspace_id = uuid.UUID(bootstrap.workspace_id)
    research_id = uuid.UUID(research["id"])

    from orion_literature import evidence as evidence_service

    session = client.app.state.database.session()
    try:
        claim = evidence_service.create_claim(
            session,
            workspace_id=workspace_id,
            research_id=research_id,
            statement="Evidence-grounded research requires traceable citations.",
            actor="test",
        )
        uncited = evidence_service.create_claim(
            session,
            workspace_id=workspace_id,
            research_id=research_id,
            statement="A claim without any citation.",
            actor="test",
        )
        citation = evidence_service.add_citation(
            session,
            workspace_id=workspace_id,
            claim_id=claim.id,
            source_id=uuid.UUID(source_id),
            locator="Abstract",
            actor="test",
        )
        evidence = evidence_service.add_evidence_record(
            session,
            workspace_id=workspace_id,
            claim_id=claim.id,
            citation_id=citation.id,
            evidence_type=EvidenceType.METADATA,
            verification_method=VerificationMethod.METADATA_LOOKUP,
            direction=EvidenceDirection.UNASSESSED,
            commit=False,
        )
        session.commit()
    finally:
        session.close()

    claims = client.get(f"/api/v1/research/{research['id']}/claims", headers=auth_headers)
    assert claims.status_code == 200
    body = claims.json()
    assert body["total"] == 2
    by_id = {item["id"]: item for item in body["items"]}
    assert by_id[str(claim.id)]["citation_count"] == 1
    assert by_id[str(claim.id)]["evidence_count"] == 1
    assert by_id[str(claim.id)]["support_status"] == "EVIDENCE_LINKED"
    assert by_id[str(uncited.id)]["citation_count"] == 0
    assert by_id[str(uncited.id)]["support_status"] == "UNVERIFIED"

    detail = client.get(f"/api/v1/claims/{claim.id}", headers=auth_headers)
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["statement"] == "Evidence-grounded research requires traceable citations."
    assert detail_body["citations"][0]["source_title"] == "Alpha Study"
    assert detail_body["citations"][0]["verification_status"] == "UNVERIFIED"
    assert detail_body["citations"][0]["source_verification_status"] == "UNVERIFIED"
    assert detail_body["evidence"][0]["id"] == str(evidence.id)
    assert detail_body["evidence"][0]["direction"] == "UNASSESSED"
    assert detail_body["evidence"][0]["verification_method"] == "METADATA_LOOKUP"


def test_claim_sources_and_claims_are_workspace_scoped(
    client: TestClient,
    auth_headers: dict[str, str],
    bootstrap: BootstrapResult,
    workspace_factory: Callable[..., BootstrapResult],
) -> None:
    research = _create_research(client, auth_headers)
    _install(client)
    searched = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json={"query": "shared source"},
    )
    source_id = searched.json()["items"][0]["id"]
    workspace_id = uuid.UUID(bootstrap.workspace_id)

    from orion_literature import evidence as evidence_service

    session = client.app.state.database.session()
    try:
        claim = evidence_service.create_claim(
            session,
            workspace_id=workspace_id,
            research_id=uuid.UUID(research["id"]),
            statement="A workspace-private claim.",
            actor="test",
        )
        evidence_service.add_citation(
            session,
            workspace_id=workspace_id,
            claim_id=claim.id,
            source_id=uuid.UUID(source_id),
            actor="test",
        )
    finally:
        session.close()

    other = workspace_factory(workspace_name="Other Claims", email="claims-other@example.test")
    other_headers = {"Authorization": f"Bearer {other.api_key}"}
    for path in (f"/api/v1/sources/{source_id}", f"/api/v1/claims/{claim.id}"):
        response = client.get(path, headers=other_headers)
        assert response.status_code == 404
    claims = client.get(f"/api/v1/research/{research['id']}/claims", headers=other_headers)
    assert claims.status_code == 404


def test_evidence_services_reject_invalid_links(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research = _create_research(client, auth_headers)
    second = _create_research(client, auth_headers, title="Second research")
    _install(client)
    first_search = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json={"query": "first study"},
    )
    source_id = uuid.UUID(first_search.json()["items"][0]["id"])
    workspace_id = uuid.UUID(bootstrap.workspace_id)

    from orion_literature import evidence as evidence_service

    session = client.app.state.database.session()
    try:
        first_claim = evidence_service.create_claim(
            session,
            workspace_id=workspace_id,
            research_id=uuid.UUID(research["id"]),
            statement="First claim.",
            actor="test",
            commit=False,
        )
        other_claim = evidence_service.create_claim(
            session,
            workspace_id=workspace_id,
            research_id=uuid.UUID(second["id"]),
            statement="Claim from another research.",
            actor="test",
            commit=False,
        )
        session.commit()
    finally:
        session.close()

    session = client.app.state.database.session()
    try:
        with pytest.raises(DomainValidationError):  # source from a different research
            evidence_service.add_citation(
                session,
                workspace_id=workspace_id,
                claim_id=other_claim.id,
                source_id=source_id,
            )
        session.rollback()
        claim = evidence_service.create_claim(
            session,
            workspace_id=workspace_id,
            research_id=uuid.UUID(research["id"]),
            statement="Second claim in same research.",
            actor="test",
            commit=False,
        )
        citation = evidence_service.add_citation(
            session,
            workspace_id=workspace_id,
            claim_id=first_claim.id,
            source_id=source_id,
            actor="test",
            commit=False,
        )
        # Idempotent: same claim/source returns the existing citation.
        again = evidence_service.add_citation(
            session,
            workspace_id=workspace_id,
            claim_id=first_claim.id,
            source_id=source_id,
            actor="test",
            commit=False,
        )
        assert again.id == citation.id
        with pytest.raises(DomainValidationError):  # citation belongs to another claim
            evidence_service.add_evidence_record(
                session,
                workspace_id=workspace_id,
                claim_id=claim.id,
                citation_id=citation.id,
                evidence_type=EvidenceType.ABSTRACT_EXCERPT,
                verification_method=VerificationMethod.DETERMINISTIC,
            )
        session.rollback()
        with pytest.raises(DomainValidationError):  # no basis
            evidence_service.add_evidence_record(
                session,
                workspace_id=workspace_id,
                claim_id=first_claim.id,
                evidence_type=EvidenceType.METADATA,
                verification_method=VerificationMethod.METADATA_LOOKUP,
            )
        session.rollback()
    finally:
        session.close()


async def test_service_reports_no_results_without_fabrication(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research = _create_research(client, auth_headers)
    service = _install(
        client,
        openalex=FakeLiteratureClient("openalex", sources=[], total=0),
        crossref=FakeLiteratureClient("crossref", sources=[], total=0),
    )
    session = client.app.state.database.session()
    try:
        result = await service.search(
            session,
            workspace_id=uuid.UUID(bootstrap.workspace_id),
            research_id=uuid.UUID(research["id"]),
            request=SourceSearchRequest(query="nothing found", limit=3),
        )
    finally:
        session.close()
    assert result.new_sources == 0
    assert result.items == []
    assert result.provider_totals == {"openalex": 0, "crossref": 0}
    sources = client.get(f"/api/v1/research/{research['id']}/sources", headers=auth_headers)
    assert sources.json()["total"] == 0


def test_source_row_is_persisted_with_expected_fields(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research = _create_research(client, auth_headers)
    _install(client)
    response = client.post(
        f"/api/v1/research/{research['id']}/sources/search",
        headers=auth_headers,
        json={"query": "persisted source"},
    )
    assert response.status_code == 200
    source_id = response.json()["items"][0]["id"]
    session = client.app.state.database.session()
    try:
        source = session.scalar(select(Source).where(Source.id == uuid.UUID(source_id)))
        assert source is not None
        assert source.workspace_id == uuid.UUID(bootstrap.workspace_id)
        assert source.research_id == uuid.UUID(research["id"])
        assert source.verification_status.value == "UNVERIFIED"
        assert source.retrieved_at is not None
        assert source.source_metadata["providers"] == ["openalex"]
    finally:
        session.close()
