"""Literature search orchestration, deduplication, persistence, and read models."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from orion_core.domain.enums import ResearchStage, SourceVerificationStatus
from orion_core.errors import DomainValidationError, NotFoundError
from orion_core.events import EVENT_SOURCES_SEARCH_FAILED, EVENT_SOURCES_SEARCHED
from orion_core.schemas import Page
from orion_core.time import utcnow
from orion_infrastructure.database.events import record_research_event
from orion_infrastructure.database.models import Citation, Claim, Research, Source
from orion_literature.cache import SearchCache
from orion_literature.clients.base import LiteratureClient
from orion_literature.errors import LiteratureProviderError, LiteratureSearchError
from orion_literature.models import SearchPage, SourceMetadata
from orion_literature.normalization import clean_text, normalize_doi
from orion_literature.schemas import (
    ProviderFailure,
    SourceCitationRead,
    SourceDetail,
    SourceRead,
    SourceSearchRequest,
    SourceSearchResponse,
)


@dataclass(slots=True)
class _Candidate:
    meta: SourceMetadata
    providers: list[str] = field(default_factory=list)
    provider_records: dict[str, dict[str, Any]] = field(default_factory=dict)


def _candidate_key(meta: SourceMetadata) -> tuple[Any, ...]:
    if meta.doi:
        return ("doi", meta.doi)
    if meta.openalex_id:
        return ("openalex", meta.openalex_id)
    if meta.crossref_id:
        return ("crossref", meta.crossref_id)
    if meta.semantic_scholar_id:
        return ("semantic_scholar", meta.semantic_scholar_id)
    return ("title", clean_text(meta.title).lower(), meta.publication_year)


def _merge_into(base: _Candidate, incoming: SourceMetadata) -> None:
    meta = base.meta
    if not meta.authors and incoming.authors:
        meta.authors = incoming.authors
    if meta.publication_year is None:
        meta.publication_year = incoming.publication_year
    if not meta.venue:
        meta.venue = incoming.venue
    if not meta.abstract:
        meta.abstract = incoming.abstract
    if not meta.doi:
        meta.doi = incoming.doi
    if not meta.openalex_id:
        meta.openalex_id = incoming.openalex_id
    if not meta.crossref_id:
        meta.crossref_id = incoming.crossref_id
    if not meta.semantic_scholar_id:
        meta.semantic_scholar_id = incoming.semantic_scholar_id
    if not meta.url:
        meta.url = incoming.url
    if not meta.pdf_url:
        meta.pdf_url = incoming.pdf_url
    if not meta.license:
        meta.license = incoming.license


class LiteratureService:
    """Coordinates providers, cache, deduplication, and persistence.

    The service holds async HTTP clients and a process-local cache. Database access is
    synchronous via the caller's SQLAlchemy session; web routes await provider I/O.
    """

    def __init__(
        self,
        clients: dict[str, LiteratureClient],
        *,
        provider_order: list[str] | None = None,
        cache: SearchCache | None = None,
    ) -> None:
        if not clients:
            raise ValueError("At least one literature client is required.")
        self.clients = clients
        self.provider_order = provider_order or list(clients.keys())
        unknown = [provider for provider in self.provider_order if provider not in clients]
        if unknown:
            raise ValueError(f"Unknown literature providers: {unknown}")
        self.cache = cache or SearchCache()

    async def aclose(self) -> None:
        for client in self.clients.values():
            await client.aclose()

    async def search(
        self,
        session: Session,
        *,
        workspace_id: uuid.UUID,
        research_id: uuid.UUID,
        request: SourceSearchRequest,
        actor: str = "user",
    ) -> SourceSearchResponse:
        research = self._get_research(session, workspace_id, research_id)
        providers = list(request.providers) if request.providers else list(self.provider_order)
        for provider in providers:
            if provider not in self.clients:
                raise DomainValidationError(f"Unknown literature provider: {provider}")

        cache_hits = 0
        provider_pages: dict[str, SearchPage] = {}
        failed: list[ProviderFailure] = []
        for provider in providers:
            key = (
                provider,
                clean_text(request.query).lower(),
                request.limit,
                request.year_from,
                request.year_to,
            )
            cached = self.cache.get(key)
            if cached is not None:
                provider_pages[provider] = cached
                cache_hits += 1
                continue
            try:
                page = await self.clients[provider].search(
                    request.query,
                    request.limit,
                    year_from=request.year_from,
                    year_to=request.year_to,
                )
            except LiteratureProviderError as exc:
                reason = str(exc.details.get("reason") or exc.code)
                failed.append(ProviderFailure(provider=provider, code=reason, message=exc.message))
                continue
            provider_pages[provider] = page
            self.cache.set(key, page)

        failed_payload = [item.model_dump() for item in failed]
        if not provider_pages:
            payload = {
                "query": request.query,
                "providers_requested": providers,
                "providers_failed": failed_payload,
            }
            record_research_event(
                session,
                research_id=research.id,
                workspace_id=workspace_id,
                event_type=EVENT_SOURCES_SEARCH_FAILED,
                stage=ResearchStage.LITERATURE_SEARCH,
                actor=actor,
                payload=payload,
            )
            session.commit()
            raise LiteratureSearchError(providers_failed=failed_payload)

        warnings: list[str] = []
        for failure in failed:
            warnings.append(f"{failure.provider}: {failure.message}")
        for provider in providers:
            warn_page = provider_pages.get(provider)
            if warn_page is not None:
                warnings.extend(warn_page.warnings)

        candidates: list[_Candidate] = []
        by_key: dict[tuple[Any, ...], int] = {}
        for provider in providers:
            candidate_page = provider_pages.get(provider)
            if candidate_page is None:
                continue
            for record in candidate_page.sources:
                key = _candidate_key(record)
                if key in by_key:
                    existing_candidate = candidates[by_key[key]]
                    _merge_into(existing_candidate, record)
                    if provider not in existing_candidate.providers:
                        existing_candidate.providers.append(provider)
                    existing_candidate.provider_records.setdefault(
                        provider, dict(record.source_metadata)
                    )
                    continue
                candidate = _Candidate(
                    meta=record.model_copy(deep=True),
                    providers=[provider],
                    provider_records={provider: dict(record.source_metadata)},
                )
                by_key[key] = len(candidates)
                candidates.append(candidate)

        existing_sources = list(
            session.scalars(
                select(Source).where(
                    Source.workspace_id == workspace_id,
                    Source.research_id == research_id,
                )
            )
        )
        by_doi = {
            normalized: stored
            for stored in existing_sources
            if (normalized := normalize_doi(stored.doi)) is not None
        }
        by_openalex = {
            stored.openalex_id: stored for stored in existing_sources if stored.openalex_id
        }
        by_crossref = {
            stored.crossref_id: stored for stored in existing_sources if stored.crossref_id
        }
        by_title = {
            (clean_text(stored.title).lower(), stored.publication_year): stored
            for stored in existing_sources
        }

        now = utcnow()
        new_sources = 0
        existing_count = 0
        items: list[SourceRead] = []
        for candidate in candidates:
            meta = candidate.meta
            match: Source | None = None
            if meta.doi and meta.doi in by_doi:
                match = by_doi[meta.doi]
            elif meta.openalex_id and meta.openalex_id in by_openalex:
                match = by_openalex[meta.openalex_id]
            elif meta.crossref_id and meta.crossref_id in by_crossref:
                match = by_crossref[meta.crossref_id]
            title_lookup = by_title.get((clean_text(meta.title).lower(), meta.publication_year))
            if match is None and title_lookup is not None:
                candidate_has_id = bool(
                    meta.doi or meta.openalex_id or meta.crossref_id or meta.semantic_scholar_id
                )
                existing_has_id = bool(
                    title_lookup.doi
                    or title_lookup.openalex_id
                    or title_lookup.crossref_id
                    or title_lookup.semantic_scholar_id
                )
                if not candidate_has_id or not existing_has_id:
                    match = title_lookup
            if match is not None:
                existing_count += 1
                items.append(SourceRead.model_validate(match))
                continue

            new_source = Source(
                workspace_id=workspace_id,
                research_id=research_id,
                title=meta.title,
                authors=[author.model_dump(exclude_none=True) for author in meta.authors],
                publication_year=meta.publication_year,
                venue=meta.venue,
                abstract=meta.abstract,
                doi=meta.doi,
                openalex_id=meta.openalex_id,
                crossref_id=meta.crossref_id,
                semantic_scholar_id=meta.semantic_scholar_id,
                url=meta.url,
                pdf_url=meta.pdf_url,
                license=meta.license,
                source_provider=meta.provider,
                verification_status=SourceVerificationStatus.UNVERIFIED,
                verified_at=None,
                retrieved_at=now,
                source_metadata={
                    "providers": list(candidate.providers),
                    "provider_records": candidate.provider_records,
                },
            )
            session.add(new_source)
            session.flush()
            new_sources += 1
            items.append(SourceRead.model_validate(new_source))
            if meta.doi:
                by_doi[meta.doi] = new_source
            if meta.openalex_id:
                by_openalex[meta.openalex_id] = new_source
            if meta.crossref_id:
                by_crossref[meta.crossref_id] = new_source
            by_title.setdefault(
                (clean_text(new_source.title).lower(), new_source.publication_year),
                new_source,
            )

        provider_totals = {
            provider: total_page.total_available for provider, total_page in provider_pages.items()
        }
        event_payload = {
            "query": request.query,
            "providers_requested": providers,
            "providers_succeeded": list(provider_pages.keys()),
            "providers_failed": failed_payload,
            "cache_hits": cache_hits,
            "new_sources": new_sources,
            "existing_sources": existing_count,
            "provider_totals": provider_totals,
            "warnings": warnings[:10],
        }
        record_research_event(
            session,
            research_id=research.id,
            workspace_id=workspace_id,
            event_type=EVENT_SOURCES_SEARCHED,
            stage=ResearchStage.LITERATURE_SEARCH,
            actor=actor,
            payload=event_payload,
        )
        session.commit()

        return SourceSearchResponse(
            query=request.query,
            providers_requested=providers,
            providers_succeeded=list(provider_pages.keys()),
            providers_failed=failed,
            warnings=warnings,
            cache_hits=cache_hits,
            new_sources=new_sources,
            existing_sources=existing_count,
            provider_totals=provider_totals,
            items=items,
        )

    def list_sources(
        self,
        session: Session,
        *,
        workspace_id: uuid.UUID,
        research_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
        query: str | None = None,
    ) -> Page[SourceRead]:
        self._get_research(session, workspace_id, research_id)
        if limit < 1 or limit > 100:
            raise DomainValidationError("limit must be between 1 and 100.")
        if offset < 0:
            raise DomainValidationError("offset must be greater than or equal to 0.")
        filters: list[Any] = [
            Source.workspace_id == workspace_id,
            Source.research_id == research_id,
        ]
        if query is not None and query.strip():
            escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            filters.append(
                or_(
                    Source.title.ilike(pattern, escape="\\"),
                    Source.abstract.ilike(pattern, escape="\\"),
                    Source.venue.ilike(pattern, escape="\\"),
                )
            )
        total = int(session.scalar(select(func.count(Source.id)).where(*filters)) or 0)
        rows = session.scalars(
            select(Source)
            .where(*filters)
            .order_by(Source.created_at.desc(), Source.title.asc())
            .limit(limit)
            .offset(offset)
        ).all()
        return Page(
            items=[SourceRead.model_validate(source) for source in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    def list_workspace_sources(
        self,
        session: Session,
        *,
        workspace_id: uuid.UUID,
        research_id: uuid.UUID | None = None,
        limit: int = 20,
        offset: int = 0,
        query: str | None = None,
    ) -> Page[SourceRead]:
        if limit < 1 or limit > 100:
            raise DomainValidationError("limit must be between 1 and 100.")
        if offset < 0:
            raise DomainValidationError("offset must be greater than or equal to 0.")
        filters: list[Any] = [Source.workspace_id == workspace_id]
        if research_id is not None:
            self._get_research(session, workspace_id, research_id)
            filters.append(Source.research_id == research_id)
        if query is not None and query.strip():
            escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            filters.append(
                or_(
                    Source.title.ilike(pattern, escape="\\"),
                    Source.abstract.ilike(pattern, escape="\\"),
                    Source.venue.ilike(pattern, escape="\\"),
                )
            )
        total = int(session.scalar(select(func.count(Source.id)).where(*filters)) or 0)
        rows = session.scalars(
            select(Source)
            .where(*filters)
            .order_by(Source.created_at.desc(), Source.title.asc())
            .limit(limit)
            .offset(offset)
        ).all()
        return Page(
            items=[SourceRead.model_validate(source) for source in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    def get_source_detail(
        self, session: Session, *, workspace_id: uuid.UUID, source_id: uuid.UUID
    ) -> SourceDetail:
        source = self.get_source(session, workspace_id=workspace_id, source_id=source_id)
        rows = session.execute(
            select(Citation, Claim)
            .join(Claim, Claim.id == Citation.claim_id)
            .where(
                Citation.source_id == source.id,
                Citation.workspace_id == workspace_id,
                Claim.workspace_id == workspace_id,
            )
            .order_by(Citation.created_at.asc())
        ).all()
        citations = [
            SourceCitationRead(
                citation_id=citation.id,
                claim_id=claim.id,
                claim_statement=claim.statement,
                claim_origin=claim.origin,
                claim_support_status=claim.support_status,
                citation_verification_status=citation.verification_status,
                locator=citation.locator,
                verified_at=citation.verified_at,
                created_at=citation.created_at,
            )
            for citation, claim in rows
        ]
        base = SourceRead.model_validate(source)
        return SourceDetail(**base.model_dump(), citations=citations)

    def get_source(
        self, session: Session, *, workspace_id: uuid.UUID, source_id: uuid.UUID
    ) -> Source:
        source = session.scalar(
            select(Source).where(
                Source.id == source_id,
                Source.workspace_id == workspace_id,
            )
        )
        if source is None:
            raise NotFoundError("Source not found.")
        return source

    def _get_research(
        self, session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID
    ) -> Research:
        research = session.scalar(
            select(Research).where(
                Research.id == research_id,
                Research.workspace_id == workspace_id,
            )
        )
        if research is None:
            raise NotFoundError("Research not found.")
        return research
