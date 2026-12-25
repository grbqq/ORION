"""Transport-agnostic DTOs for literature, claims, citations, and evidence."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from orion_core.domain.enums import (
    CitationVerificationStatus,
    ClaimOrigin,
    ClaimSupportStatus,
    ClaimType,
    EvidenceDirection,
    EvidenceType,
    SourceVerificationStatus,
    VerificationMethod,
)
from orion_core.domain.types import UTCDateTime
from orion_literature.models import Author

ProviderLiteral = Literal["openalex", "crossref"]


class SourceSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=10, ge=1, le=25)
    providers: list[ProviderLiteral] | None = None
    year_from: int | None = Field(default=None, ge=1500, le=2100)
    year_to: int | None = Field(default=None, ge=1500, le=2100)

    @field_validator("query")
    @classmethod
    def _validate_query(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError("query must contain at least 3 non-blank characters")
        return stripped

    @field_validator("providers")
    @classmethod
    def _validate_providers(
        cls, value: list[ProviderLiteral] | None
    ) -> list[ProviderLiteral] | None:
        if value is None:
            return None
        if not value:
            return None
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def _validate_years(self) -> SourceSearchRequest:
        if (
            self.year_from is not None
            and self.year_to is not None
            and self.year_from > self.year_to
        ):
            raise ValueError("year_from must be less than or equal to year_to")
        return self


class SourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    research_id: uuid.UUID
    title: str
    authors: list[Author]
    publication_year: int | None
    venue: str | None
    abstract: str | None
    doi: str | None
    openalex_id: str | None
    crossref_id: str | None
    semantic_scholar_id: str | None
    url: str | None
    pdf_url: str | None
    license: str | None
    source_provider: str
    verification_status: SourceVerificationStatus
    verified_at: UTCDateTime | None
    retrieved_at: UTCDateTime
    source_metadata: dict[str, Any]
    created_at: UTCDateTime


class ProviderFailure(BaseModel):
    provider: str
    code: str
    message: str


class SourceSearchResponse(BaseModel):
    query: str
    providers_requested: list[str]
    providers_succeeded: list[str]
    providers_failed: list[ProviderFailure]
    warnings: list[str]
    cache_hits: int
    new_sources: int
    existing_sources: int
    provider_totals: dict[str, int | None]
    items: list[SourceRead]


class SourceCitationRead(BaseModel):
    citation_id: uuid.UUID
    claim_id: uuid.UUID
    claim_statement: str
    claim_origin: ClaimOrigin
    claim_support_status: ClaimSupportStatus
    citation_verification_status: CitationVerificationStatus
    locator: str | None
    verified_at: UTCDateTime | None
    created_at: UTCDateTime


class SourceDetail(SourceRead):
    citations: list[SourceCitationRead]


class ClaimRead(BaseModel):
    id: uuid.UUID
    research_id: uuid.UUID
    hypothesis_id: uuid.UUID | None
    statement: str
    claim_type: ClaimType
    origin: ClaimOrigin
    evidence_required: bool
    support_status: ClaimSupportStatus
    citation_count: int
    evidence_count: int
    created_at: UTCDateTime
    updated_at: UTCDateTime


class CitationRead(BaseModel):
    id: uuid.UUID
    source_id: uuid.UUID
    source_title: str
    source_verification_status: SourceVerificationStatus
    locator: str | None
    quoted_text: str | None
    verification_status: CitationVerificationStatus
    verification_method: VerificationMethod | None
    verified_at: UTCDateTime | None
    created_at: UTCDateTime


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID | None
    citation_id: uuid.UUID | None
    experiment_run_id: uuid.UUID | None
    evidence_type: EvidenceType
    excerpt: str | None
    direction: EvidenceDirection
    verification_method: VerificationMethod
    created_at: UTCDateTime


class ClaimDetail(ClaimRead):
    citations: list[CitationRead]
    evidence: list[EvidenceRead]
