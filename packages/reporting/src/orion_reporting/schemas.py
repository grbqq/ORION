"""Report DTOs."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel

from orion_core.domain.enums import ContentOrigin, ReportStatus
from orion_core.domain.types import UTCDateTime


class ReportSectionRead(BaseModel):
    id: uuid.UUID
    order_index: int
    key: str
    title: str
    content_markdown: str
    content_origin: ContentOrigin
    evidence_refs: list[dict[str, Any]]
    created_at: UTCDateTime


class ReportRead(BaseModel):
    id: uuid.UUID
    research_id: uuid.UUID
    title: str
    version: int
    status: ReportStatus
    audit_record_id: uuid.UUID | None
    generated_at: UTCDateTime | None
    created_at: UTCDateTime
    section_count: int


class ReportDetail(ReportRead):
    sections: list[ReportSectionRead]
