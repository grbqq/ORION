"""Crossref works client and normaliser."""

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
    normalize_orcid,
    normalize_url,
    normalize_year,
    strip_markup,
    truncate,
)
from orion_literature.transport import AsyncJsonTransport, SleepFn

_BASE_URL = "https://api.crossref.org"
_SELECT = (
    "DOI,title,author,issued,published-print,published-online,container-title,"
    "URL,abstract,license,type,is-referenced-by-count,publisher"
)


def _optional_count(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _first_text(value: Any) -> str:
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item.strip():
                return clean_text(item)
    return ""


def _crossref_year(item: dict[str, Any]) -> int | None:
    for key in ("published-print", "published-online", "issued"):
        container = item.get(key)
        if not isinstance(container, dict):
            continue
        date_parts = container.get("date-parts")
        if not isinstance(date_parts, list) or not date_parts:
            continue
        first = date_parts[0]
        if isinstance(first, list) and first:
            year = normalize_year(first[0])
            if year is not None:
                return year
    return None


def _license_value(item: dict[str, Any]) -> str | None:
    licenses = item.get("license")
    if not isinstance(licenses, list):
        return None
    for entry in licenses:
        if not isinstance(entry, dict):
            continue
        candidate = entry.get("URL") or entry.get("url")
        if isinstance(candidate, str) and candidate.strip():
            return normalize_license(candidate)
    return None


class CrossrefClient(LiteratureClient):
    provider_name = "crossref"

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
            "query.bibliographic": query_text,
            "rows": limit,
            "select": _SELECT,
        }
        filters: list[str] = []
        if year_from is not None:
            filters.append(f"from-pub-date:{year_from}-01-01")
        if year_to is not None:
            filters.append(f"until-pub-date:{year_to}-12-31")
        if filters:
            params["filter"] = ",".join(filters)
        if self._contact_email:
            params["mailto"] = self._contact_email

        payload = await self._transport.get_json(f"{_BASE_URL}/works", params=params)
        message = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(message, dict) or not isinstance(message.get("items"), list):
            raise LiteratureProviderError(
                "The literature provider returned an invalid response.",
                provider=self.provider_name,
                reason="invalid_response",
            )
        raw_items: list[Any] = message["items"]
        sources: list[SourceMetadata] = []
        skipped = 0
        for raw in raw_items:
            try:
                source = self._normalise_item(raw)
            except (TypeError, ValueError):
                source = None
            if source is None:
                skipped += 1
            else:
                sources.append(source)
        warnings: list[str] = []
        if skipped:
            warnings.append(f"Crossref returned {skipped} record(s) without usable metadata.")
        return SearchPage(
            provider=self.provider_name,
            sources=sources,
            total_available=_optional_count(message.get("total-results")),
            warnings=warnings,
        )

    async def get_by_doi(self, doi: str) -> SourceMetadata | None:
        normalized = normalize_doi(doi)
        if normalized is None:
            return None
        url = f"{_BASE_URL}/works/{quote(normalized, safe='/')}"
        params = {"mailto": self._contact_email} if self._contact_email else None
        try:
            payload = await self._transport.get_json(url, params=params)
        except LiteratureProviderError as exc:
            if exc.upstream_status == 404:
                return None
            raise
        message = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(message, dict):
            raise LiteratureProviderError(
                "The literature provider returned an invalid response.",
                provider=self.provider_name,
                reason="invalid_response",
            )
        try:
            return self._normalise_item(message)
        except (TypeError, ValueError) as exc:
            raise LiteratureProviderError(
                "The literature provider returned an invalid record.",
                provider=self.provider_name,
                reason="invalid_response",
            ) from exc

    def _normalise_item(self, raw: Any) -> SourceMetadata | None:
        if not isinstance(raw, dict):
            return None
        title = truncate(_first_text(raw.get("title")), 2_000)
        if not title:
            return None
        doi = normalize_doi(raw.get("DOI"))

        authors: list[Author] = []
        raw_authors = raw.get("author")
        if isinstance(raw_authors, list):
            for entry in raw_authors[:100]:
                if not isinstance(entry, dict):
                    continue
                name_value = " ".join(
                    part
                    for part in (
                        clean_text(entry.get("given")),
                        clean_text(entry.get("family")),
                    )
                    if part
                )
                if not name_value:
                    name_value = clean_text(entry.get("name"))
                if not name_value:
                    continue
                authors.append(
                    Author(
                        name=truncate(name_value, 300), orcid=normalize_orcid(entry.get("ORCID"))
                    )
                )

        venue_value = _first_text(raw.get("container-title"))
        venue = truncate(venue_value, 400) if venue_value else None
        abstract = strip_markup(raw.get("abstract")) or None
        if abstract is not None:
            abstract = truncate(abstract, 50_000)
        url = normalize_url(raw.get("URL"))
        if url is None and doi:
            url = f"https://doi.org/{doi}"

        metadata = {
            "crossref_type": clean_text(raw.get("type")) or None,
            "cited_by_count": _optional_count(raw.get("is-referenced-by-count")),
            "publisher": clean_text(raw.get("publisher")) or None,
        }
        return SourceMetadata(
            provider=self.provider_name,
            title=title,
            authors=authors,
            publication_year=_crossref_year(raw),
            venue=venue,
            abstract=abstract,
            doi=doi,
            url=url,
            license=_license_value(raw),
            source_metadata=metadata,
        )

    async def aclose(self) -> None:
        await self._transport.aclose()
