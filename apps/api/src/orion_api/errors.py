"""Uniform API error envelope and exception handlers.

Public responses never include SQL, stack traces, provider bodies, or secrets.
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from orion_core.errors import (
    AuthenticationError,
    OrionError,
    RateLimitError,
    ServiceUnavailableError,
)
from orion_core.security import redact_text

logger = logging.getLogger("orion_api.errors")

_HTTP_CODES = {
    400: "bad_request",
    401: "authentication_required",
    403: "permission_denied",
    404: "not_found",
    405: "method_not_allowed",
    406: "not_acceptable",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "rate_limit_exceeded",
    500: "internal_error",
    503: "service_unavailable",
}


def request_id_for(request: Request) -> str:
    request_id = getattr(request.state, "request_id", None)
    if isinstance(request_id, str) and request_id:
        return request_id
    return uuid4().hex


def error_payload(
    *,
    code: str,
    message: str,
    request_id: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "error": {
            "code": code,
            "message": redact_text(message),
            "request_id": request_id,
        }
    }
    if details:
        body["error"]["details"] = details
    return body


def _headers_for(exc: OrionError | StarletteHTTPException) -> dict[str, str]:
    headers: dict[str, str] = {}
    status = getattr(exc, "status_code", 500)
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    if isinstance(exc, RateLimitError):
        headers["Retry-After"] = str(exc.retry_after_seconds)
    return headers


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(OrionError)
    async def orion_error_handler(request: Request, exc: OrionError) -> JSONResponse:
        request_id = request_id_for(request)
        if exc.status_code >= 500:
            logger.error(
                "application_error",
                extra={
                    "event": "application_error",
                    "error_code": exc.code,
                },
            )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(
                code=exc.code,
                message=exc.message,
                request_id=request_id,
                details=exc.details or None,
            ),
            headers=_headers_for(exc),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = []
        for item in exc.errors():
            errors.append(
                {
                    "location": [str(part) for part in item.get("loc", [])],
                    "type": str(item.get("type", "validation_error")),
                    "message": str(item.get("msg", "Invalid value")),
                }
            )
        return JSONResponse(
            status_code=422,
            content=error_payload(
                code="validation_error",
                message="Request validation failed.",
                request_id=request_id_for(request),
                details={"errors": errors[:20]},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(exc.status_code, "http_error")
        if exc.status_code == 404:
            message = "The requested resource was not found."
        elif exc.status_code == 405:
            message = "The HTTP method is not allowed for this route."
        elif exc.status_code >= 500:
            message = "The service could not complete the request."
        else:
            message = (
                str(exc.detail) if exc.detail and isinstance(exc.detail, str) else "Request failed."
            )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(
                code=code,
                message=message,
                request_id=request_id_for(request),
            ),
            headers=getattr(exc, "headers", None) or {},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled_exception",
            extra={"event": "unhandled_exception", "error_code": type(exc).__name__},
        )
        return JSONResponse(
            status_code=500,
            content=error_payload(
                code="internal_error",
                message="An unexpected error occurred.",
                request_id=request_id_for(request),
            ),
        )


def not_ready() -> ServiceUnavailableError:
    return ServiceUnavailableError("The database is not ready.")


def authentication_error() -> AuthenticationError:
    return AuthenticationError()
