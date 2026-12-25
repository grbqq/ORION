"""Structured logging with request/research context and secret redaction.

No telemetry is sent anywhere: logs go to the process standard error stream (or a
caller-supplied handler in tests).
"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from orion_core.config import Settings
from orion_core.security import redact_text

_LOG_CONTEXT_FIELDS: tuple[str, ...] = (
    "request_id",
    "research_id",
    "task_id",
    "agent_run_id",
)

_CONTEXT_VARS: dict[str, ContextVar[str | None]] = {
    field: ContextVar(f"orion_{field}", default=None) for field in _LOG_CONTEXT_FIELDS
}

# Additional structured fields are whitelisted so arbitrary objects (which might carry
# sensitive payloads) cannot be dumped into logs by accident.
_ALLOWED_EXTRA_FIELDS: tuple[str, ...] = (
    "event",
    "http_method",
    "http_path",
    "http_status",
    "duration_ms",
    "provider",
    "model_id",
    "error_code",
    "attempt",
    "retry_after_seconds",
    "agent_role",
    "stage",
    "task_status",
    "experiment_id",
    "run_id",
    "report_id",
    "audit_id",
    "workspace_id",
)


def get_log_context() -> dict[str, str | None]:
    """Return the current logging context values."""

    return {field: var.get() for field, var in _CONTEXT_VARS.items()}


def current_request_id() -> str | None:
    return _CONTEXT_VARS["request_id"].get()


@contextmanager
def log_context(
    *,
    request_id: str | None = None,
    research_id: str | None = None,
    task_id: str | None = None,
    agent_run_id: str | None = None,
) -> Iterator[None]:
    """Temporarily bind logging context values for the current async/thread task."""

    supplied = {
        "request_id": request_id,
        "research_id": research_id,
        "task_id": task_id,
        "agent_run_id": agent_run_id,
    }
    tokens: list[tuple[ContextVar[str | None], Any]] = []
    for field, value in supplied.items():
        if value is not None:
            tokens.append((_CONTEXT_VARS[field], _CONTEXT_VARS[field].set(value)))
    try:
        yield
    finally:
        for var, token in reversed(tokens):
            var.reset(token)


def _safe_extra_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return redact_text(str(value))


class JsonFormatter(logging.Formatter):
    """Format a log record as a single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "module": record.module,
            "message": redact_text(record.getMessage()),
        }
        for field, var in _CONTEXT_VARS.items():
            value = var.get()
            if value:
                payload[field] = value
        for field in _ALLOWED_EXTRA_FIELDS:
            if hasattr(record, field):
                payload[field] = _safe_extra_value(getattr(record, field))
        if record.exc_info:
            payload["exception"] = redact_text(self.formatException(record.exc_info))
        if record.stack_info:
            payload["stack_info"] = redact_text(record.stack_info)
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


class TextFormatter(logging.Formatter):
    """Human-readable formatter for local development."""

    def format(self, record: logging.LogRecord) -> str:
        context = " ".join(
            f"{field}={var.get()}" for field, var in _CONTEXT_VARS.items() if var.get()
        )
        base = (
            f"{datetime.fromtimestamp(record.created, UTC).isoformat()} "
            f"{record.levelname} {record.name}: {redact_text(record.getMessage())}"
        )
        if context:
            base = f"{base} [{context}]"
        if record.exc_info:
            base = f"{base}\n{redact_text(self.formatException(record.exc_info))}"
        return base


def build_handler(settings: Settings) -> logging.Handler:
    handler = logging.StreamHandler(stream=sys.stderr)
    handler.setFormatter(JsonFormatter() if settings.log_json else TextFormatter())
    handler.setLevel(settings.log_level)
    setattr(handler, "_orion_handler", True)  # noqa: B010 - marker attribute
    return handler


def configure_logging(settings: Settings) -> None:
    """Install the ORION log handler without disturbing unrelated handlers."""

    root = logging.getLogger()
    for existing in list(root.handlers):
        if getattr(existing, "_orion_handler", False):
            root.removeHandler(existing)
    root.addHandler(build_handler(settings))
    root.setLevel(settings.log_level)
    # Third-party libraries can be noisy at INFO; keep warnings visible.
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    # Route Uvicorn's server logs through ORION's handler. HTTP access logging is
    # handled by ObservabilityMiddleware with request IDs and duration, so Uvicorn's
    # duplicate access logger is disabled.
    for server_logger in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(server_logger)
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
        logger.propagate = True
    access_logger = logging.getLogger("uvicorn.access")
    for handler in list(access_logger.handlers):
        access_logger.removeHandler(handler)
    access_logger.disabled = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
