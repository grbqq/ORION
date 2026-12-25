"""Scholarly metadata clients."""

from orion_literature.clients.base import LiteratureClient, build_user_agent
from orion_literature.clients.crossref import CrossrefClient
from orion_literature.clients.openalex import OpenAlexClient

__all__ = [
    "CrossrefClient",
    "LiteratureClient",
    "OpenAlexClient",
    "build_user_agent",
]
