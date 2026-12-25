"""Shared ORM mixins and portable column types."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, DateTime, ForeignKey, Uuid, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from orion_core.time import utcnow


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )


class TimestampMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
        server_default=func.now(),
    )


class WorkspaceScopedMixin:
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def enum_type(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """Store a StrEnum as VARCHAR with a check constraint (portable across backends)."""

    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        length=48,
        create_constraint=True,
        validate_strings=True,
        values_callable=lambda enum_class: [member.value for member in enum_class],
    )


def json_type() -> JSON:
    """JSON on SQLite; JSONB on PostgreSQL."""

    return JSON().with_variant(JSONB(), "postgresql")


__all__ = [
    "CreatedAtMixin",
    "TimestampMixin",
    "UUIDPrimaryKeyMixin",
    "WorkspaceScopedMixin",
    "enum_type",
    "json_type",
]
