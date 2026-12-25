"""ASGI middleware: request IDs, safe structured request logs, security headers, metrics.

Request IDs are accepted from a client only when they match a tight character/length
pattern; otherwise a fresh identifier is generated. Request bodies and query strings
are never logged.
"""

from __future__ import annotations

import json
import re
import time
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from orion_api.errors import error_payload
from orion_core.logging import get_logger, log_context
from orion_infrastructure.observability.metrics import MetricsRegistry

logger = get_logger("orion_api.http")

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_UUID_SEGMENT_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)


def _incoming_request_id(scope: Scope) -> str | None:
    for key, value in scope.get("headers", []):
        if key.lower() == b"x-request-id":
            candidate = value.decode("latin-1").strip()
            if _REQUEST_ID_RE.match(candidate):
                return candidate
            return None
    return None


def _route_path(scope: Scope) -> str:
    """Return a low-cardinality route label without logging raw query strings.

    FastAPI's included routers may expose only the inner route path on the route
    object, so the request path is used with UUID segments normalised to ``{id}``.
    Unmatched paths are collapsed to ``unmatched`` to bound metric cardinality.
    """

    if scope.get("route") is None:
        return "unmatched"
    raw_path = str(scope.get("path", "/"))
    return _UUID_SEGMENT_RE.sub("{id}", raw_path)


class ObservabilityMiddleware:
    """Pure ASGI middleware wrapping every HTTP response."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        api_prefix: str,
        metrics: MetricsRegistry,
    ) -> None:
        self.app = app
        self.api_prefix = api_prefix.rstrip("/") or "/"
        self.metrics = metrics

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _incoming_request_id(scope) or uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        method = str(scope.get("method", "GET")).upper()
        start = time.perf_counter()
        status_holder = {"status": 500}
        response_started = False
        path = str(scope.get("path", "/"))

        async def send_with_headers(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_holder["status"] = int(message["status"])
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                if path.startswith(self.api_prefix) or path in ("/health", "/ready"):
                    headers["Cache-Control"] = "no-store"
                    headers["Content-Security-Policy"] = (
                        "default-src 'none'; frame-ancestors 'none'"
                    )
            await send(message)

        with log_context(request_id=request_id):
            try:
                await self.app(scope, receive, send_with_headers)
            except Exception as exc:
                logger.exception(
                    "unhandled_exception",
                    extra={
                        "event": "unhandled_exception",
                        "error_code": type(exc).__name__,
                    },
                )
                if not response_started:
                    body = json.dumps(
                        error_payload(
                            code="internal_error",
                            message="An unexpected error occurred.",
                            request_id=request_id,
                        )
                    ).encode("utf-8")
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 500,
                            "headers": [
                                (b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode()),
                                (REQUEST_ID_HEADER.lower().encode(), request_id.encode()),
                                (b"cache-control", b"no-store"),
                                (b"content-security-policy", b"default-src 'none'"),
                            ],
                        }
                    )
                    await send({"type": "http.response.body", "body": body})
            finally:
                duration_ms = round((time.perf_counter() - start) * 1000, 3)
                route = _route_path(scope)
                status = status_holder["status"]
                self.metrics.record_request(method, route, status, duration_ms)
                logger.info(
                    "http_request_completed",
                    extra={
                        "event": "http_request_completed",
                        "http_method": method,
                        "http_path": route,
                        "http_status": status,
                        "duration_ms": duration_ms,
                    },
                )
