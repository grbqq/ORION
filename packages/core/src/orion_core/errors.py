"""Typed ORION errors.

API handlers translate these into a uniform error envelope. Error messages must be
safe to show to a client: they must never contain secrets, raw provider bodies, SQL,
or stack traces.
"""

from __future__ import annotations

from typing import Any


class OrionError(Exception):
    """Base class for application and domain errors."""

    code: str = "orion_error"
    status_code: int = 500
    default_message: str = "An unexpected ORION error occurred."

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.default_message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)


class DomainValidationError(OrionError):
    code = "validation_error"
    status_code = 422
    default_message = "The request contains invalid data."


class NotFoundError(OrionError):
    code = "not_found"
    status_code = 404
    default_message = "The requested resource was not found."


class ConflictError(OrionError):
    code = "conflict"
    status_code = 409
    default_message = "The operation conflicts with the current state."


class StateTransitionError(ConflictError):
    code = "invalid_state_transition"
    default_message = "The requested state transition is not allowed."


class AuthenticationError(OrionError):
    code = "authentication_required"
    status_code = 401
    default_message = "A valid API key is required."


class PermissionDeniedError(OrionError):
    code = "permission_denied"
    status_code = 403
    default_message = "You do not have permission to perform this action."


class RateLimitError(OrionError):
    code = "rate_limit_exceeded"
    status_code = 429
    default_message = "Too many requests. Try again later."

    def __init__(self, message: str | None = None, *, retry_after_seconds: int = 60) -> None:
        super().__init__(message, details={"retry_after_seconds": retry_after_seconds})
        self.retry_after_seconds = retry_after_seconds


class ServiceUnavailableError(OrionError):
    code = "service_unavailable"
    status_code = 503
    default_message = "The service is not ready."


class ImmutableRecordError(ConflictError):
    code = "immutable_record"
    default_message = "This record is immutable and cannot be modified."


class ArtifactError(OrionError):
    code = "artifact_error"
    status_code = 400
    default_message = "The artifact operation failed."


class ConfigurationError(OrionError):
    code = "configuration_error"
    status_code = 500
    default_message = "ORION is not configured correctly."


class WorkflowError(OrionError):
    code = "workflow_error"
    status_code = 500
    default_message = "The research workflow failed."


class WorkflowCancelled(OrionError):
    code = "workflow_cancelled"
    status_code = 409
    default_message = "The research workflow was cancelled."


class AgentLimitExceeded(OrionError):
    code = "agent_limit_exceeded"
    status_code = 409
    default_message = "An agent execution limit was exceeded."


class ProviderError(OrionError):
    """Provider-originated failure with a safe, normalised message."""

    code = "provider_error"
    status_code = 502
    default_message = "The model provider request failed."
