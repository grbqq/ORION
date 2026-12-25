"""Normalised scholarly metadata value objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Author(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=300)
    orcid: str | None = Field(default=None, max_length=32)


class SourceMetadata(BaseModel):
    """Provider-neutral bibliographic metadata for one work.

    ``source_provider`` identifies the provider that produced this record. The
    ``source_metadata`` dict contains bounded provider-specific details for provenance
    and is never treated as instructions.
    """

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=1, max_length=2_000)
    authors: list[Author] = Field(default_factory=list, max_length=100)
    publication_year: int | None = Field(default=None, ge=1500, le=2100)
    venue: str | None = Field(default=None, max_length=400)
    abstract: str | None = Field(default=None, max_length=50_000)
    doi: str | None = Field(default=None, max_length=255)
    openalex_id: str | None = Field(default=None, max_length=64)
    crossref_id: str | None = Field(default=None, max_length=64)
    semantic_scholar_id: str | None = Field(default=None, max_length=64)
    url: str | None = Field(default=None, max_length=2_000)
    pdf_url: str | None = Field(default=None, max_length=2_000)
    license: str | None = Field(default=None, max_length=160)
    source_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("provider")
    @classmethod
    def _provider_not_blank(cls, value: str) -> str:
        stripped = value.strip().lower()
        if not stripped:
            raise ValueError("provider must not be blank")
        return stripped

    @field_validator("title")
    @classmethod
    def _title_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("title must not be blank")
        return stripped


@dataclass(frozen=True, slots=True)
class SearchPage:
    """One provider's bounded result page plus safe warnings."""

    provider: str
    sources: list[SourceMetadata]
    total_available: int | None = None
    warnings: list[str] = field(default_factory=list)
