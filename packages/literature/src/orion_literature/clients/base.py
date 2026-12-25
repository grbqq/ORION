"""Literature client contract and shared helpers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from orion_core import __version__
from orion_literature.models import SearchPage, SourceMetadata


def build_user_agent(contact_email: str | None) -> str:
    base = f"ORION/{__version__} (open-source research platform)"
    if contact_email:
        return f"{base} mailto:{contact_email}"
    return base


class LiteratureClient(ABC):
    """Provider-neutral scholarly metadata client.

    Clients only retrieve metadata. They do not download full texts or bypass access
    controls. Metadata is treated as untrusted external data.
    """

    provider_name: ClassVar[str] = "unknown"

    @abstractmethod
    async def search(
        self,
        query: str,
        limit: int,
        *,
        year_from: int | None = None,
        year_to: int | None = None,
    ) -> SearchPage:
        """Search works and return a bounded page of normalised metadata."""

    @abstractmethod
    async def get_by_doi(self, doi: str) -> SourceMetadata | None:
        """Look up one record by DOI; return None when the provider has no match."""

    async def aclose(self) -> None:
        return None
