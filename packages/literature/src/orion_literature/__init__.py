"""ORION literature and evidence: scholarly metadata, claims, citations, evidence."""

from orion_literature.cache import SearchCache
from orion_literature.clients import CrossrefClient, LiteratureClient, OpenAlexClient
from orion_literature.errors import LiteratureProviderError, LiteratureSearchError
from orion_literature.factory import build_literature_service
from orion_literature.models import Author, SearchPage, SourceMetadata
from orion_literature.service import LiteratureService

__all__ = [
    "Author",
    "CrossrefClient",
    "LiteratureClient",
    "LiteratureProviderError",
    "LiteratureSearchError",
    "LiteratureService",
    "OpenAlexClient",
    "SearchCache",
    "SearchPage",
    "SourceMetadata",
    "build_literature_service",
]
