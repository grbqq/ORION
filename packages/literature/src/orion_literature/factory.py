"""Construct the literature service from ORION settings."""

from __future__ import annotations

from orion_core.config import Settings
from orion_literature.cache import SearchCache
from orion_literature.clients.crossref import CrossrefClient
from orion_literature.clients.openalex import OpenAlexClient
from orion_literature.service import LiteratureService


def build_literature_service(settings: Settings) -> LiteratureService:
    """Create real OpenAlex and Crossref clients with process-level caching."""

    openalex = OpenAlexClient(
        contact_email=settings.literature_contact_email,
        timeout_seconds=settings.literature_timeout_seconds,
        max_retries=settings.literature_max_retries,
    )
    crossref = CrossrefClient(
        contact_email=settings.literature_contact_email,
        timeout_seconds=settings.literature_timeout_seconds,
        max_retries=settings.literature_max_retries,
    )
    return LiteratureService(
        {"openalex": openalex, "crossref": crossref},
        provider_order=["openalex", "crossref"],
        cache=SearchCache(ttl_seconds=900.0, max_entries=256),
    )
