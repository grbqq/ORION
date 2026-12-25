"""Pagination validation shared by application services."""

from __future__ import annotations

from orion_core.errors import DomainValidationError


def validate_pagination(limit: int, offset: int) -> None:
    if limit < 1 or limit > 100:
        raise DomainValidationError("limit must be between 1 and 100.")
    if offset < 0:
        raise DomainValidationError("offset must be greater than or equal to 0.")
