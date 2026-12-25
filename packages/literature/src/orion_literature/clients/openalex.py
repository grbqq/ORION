"""OpenAlex works client and normaliser."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx

from orion_core.errors import DomainValidationError
from orion_literature.clients.base import LiteratureClient, build_user_agent
from orion_literature.errors import LiteratureProviderError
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
    truncate,
)
from orion_literature.transport import AsyncJsonTransport, SleepFn

_BASE_URL = "https://api.openalex.org"
_SELECT = (
    "id,doi,title,display_name,publication_year,authorships,primary_location,"
    "best_oa_location,open_access,abstract_inverted_index,type,cited_by_count,ids"
)


def _optional_count(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


class OpenAlexClient(LiteratureClient):
    provider_name = "openalex"

    def __init__(
        self,
        *,
        contact_email: str | None = None,
        timeout_seconds: float = 20.0,
        max_retries: int = 2,
        rate_limit_interval_seconds: float = 0.2,
        http_client: httpx.AsyncClient | None = None,
        user_agent: str | None = None,
        sleep: SleepFn | None = None,
        monotonic: Callable[[], float] | None = None,
    ) -> None:
        self._contact_email = contact_email
        transport_kwargs: dict[str, Any] = {
            "provider": self.provider_name,
            "http_client": http_client,
            "timeout_seconds": timeout_seconds,
            "max_retries": max_retries,
            "rate_limit_interval_seconds": rate_limit_interval_seconds,
            "user_agent": user_agent or build_user_agent(contact_email),
        }
        if sleep is not None:
            transport_kwargs["sleep"] = sleep
        if monotonic is not None:
            transport_kwargs["monotonic"] = monotonic
        self._transport = AsyncJsonTransport(**transport_kwargs)

    async def search(
        self,
        query: str,
        limit: int,
        *,
        year_from: int | None = None,
        year_to: int | None = None,
    ) -> SearchPage:
        query_text = query.strip()
        if not query_text:
            raise DomainValidationError("Search query must not be blank.")
        if limit < 1 or limit > 50:
            raise DomainValidationError("limit must be between 1 and 50.")
        params: dict[str, Any] = {
            "search": query_text,
            "per-page": limit,
            "select": _SELECT,
        }
        filters: list[str] = []
        if year_from is not None:
            filters.append(f"from_publication_date:{year_from}-01-01")
        if year_to is not None:
            filters.append(f"to_publication_date:{year_to}-12-31")
        if filters:
            params["filter"] = ",".join(filters)
        if self._contact_email:
            params["mailto"] = self._contact_email

        payload = await self._transport.get_json(f"{_BASE_URL}/works", params=params)
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise LiteratureProviderError(
                "The literature provider returned an invalid response.",
                provider=self.provider_name,
                reason="invalid_response",
            )
        raw_results: list[Any] = payload["results"]
        sources: list[SourceMetadata] = []
        skipped = 0
        for raw in raw_results:
            try:
                source = self._normalise_work(raw)
            except (TypeError, ValueError):
                source = None
            if source is None:
                skipped += 1
            else:
                sources.append(source)
        total_available = _optional_count(_dict(payload.get("meta")).get("count"))
        warnings: list[str] = []
        if skipped:
            warnings.append(f"OpenAlex returned {skipped} record(s) without usable metadata.")
        return SearchPage(
            provider=self.provider_name,
            sources=sources,
            total_available=total_available,
            warnings=warnings,
        )

    async def get_by_doi(self, doi: str) -> SourceMetadata | None:
        normalized = normalize_doi(doi)
        if normalized is None:
            return None
        url = f"{_BASE_URL}/works/https://doi.org/{quote(normalized, safe='/')}"
        params = {"mailto": self._contact_email} if self._contact_email else None
        try:
            payload = await self._transport.get_json(url, params=params)
        except LiteratureProviderError as exc:
            if exc.upstream_status == 404:
                return None
            raise
        if not isinstance(payload, dict):
            raise LiteratureProviderError(
                "The literature provider returned an invalid response.",
                provider=self.provider_name,
                reason="invalid_response",
            )
        try:
            return self._normalise_work(payload)
        except (TypeError, ValueError) as exc:
            raise LiteratureProviderError(
                "The literature provider returned an invalid record.",
                provider=self.provider_name,
                reason="invalid_response",
            ) from exc

    def _normalise_work(self, raw: Any) -> SourceMetadata | None:
        if not isinstance(raw, dict):
            return None
        title = truncate(clean_text(raw.get("title") or raw.get("display_name")), 2_000)
        if not title:
            return None

        ids = _dict(raw.get("ids"))
        doi = normalize_doi(raw.get("doi") or ids.get("doi"))
        openalex_id = normalize_openalex_id(raw.get("id") or ids.get("openalex"))

        authors: list[Author] = []
        authorships = raw.get("authorships")
        if isinstance(authorships, list):
            for authorship in authorships[:100]:
                if not isinstance(authorship, dict):
                    continue
                author = _dict(authorship.get("author"))
                name = truncate(clean_text(author.get("display_name")), 300)
                if not name:
                    continue
                authors.append(Author(name=name, orcid=normalize_orcid(author.get("orcid"))))

        primary = _dict(raw.get("primary_location"))
        primary_source = _dict(primary.get("source"))
        venue_value = clean_text(primary_source.get("display_name"))
        venue = truncate(venue_value, 400) if venue_value else None
        best_oa = _dict(raw.get("best_oa_location"))
        open_access = _dict(raw.get("open_access"))

        landing_url = normalize_url(primary.get("landing_page_url"))
        if landing_url is None and doi:
            landing_url = f"https://doi.org/{doi}"
        if landing_url is None and isinstance(raw.get("id"), str):
            landing_url = normalize_url(raw.get("id"))

        pdf_url = normalize_url(best_oa.get("pdf_url")) or normalize_url(primary.get("pdf_url"))
        license_value = normalize_license(primary.get("license") or best_oa.get("license"))
        abstract = reconstruct_openalex_abstract(raw.get("abstract_inverted_index"))

        metadata = {
            "openalex_type": clean_text(raw.get("type")) or None,
            "cited_by_count": _optional_count(raw.get("cited_by_count")),
            "is_open_access": bool(open_access.get("is_oa")),
            "open_access_status": clean_text(open_access.get("oa_status")) or None,
        }
        return SourceMetadata(
            provider=self.provider_name,
            title=title,
            authors=authors,
            publication_year=normalize_year(raw.get("publication_year")),
            venue=venue,
            abstract=abstract,
            doi=doi,
            openalex_id=openalex_id,
            url=landing_url,
            pdf_url=pdf_url,
            license=license_value,
            source_metadata=metadata,
        )

    async def aclose(self) -> None:
        await self._transport.aclose()
