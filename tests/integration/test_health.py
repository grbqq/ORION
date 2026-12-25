from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from orion_core import __version__


def test_health_is_public_and_versioned(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "ORION"
    assert body["version"] == __version__
    assert body["environment"] == "test"
    assert "timestamp" in body
    assert response.headers["X-Request-ID"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"


def test_health_alias_is_available(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_client_request_id_is_echoed(client: TestClient) -> None:
    request_id = "client-request-123"
    response = client.get("/api/v1/health", headers={"X-Request-ID": request_id})
    assert response.headers["X-Request-ID"] == request_id


def test_invalid_client_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "bad\nvalue"})
    assert response.headers["X-Request-ID"] != "bad\nvalue"
    assert len(response.headers["X-Request-ID"]) == 32


def test_ready_checks_database(client: TestClient) -> None:
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["database"] == "ok"


def test_ready_returns_503_when_database_is_unavailable(
    client: TestClient, monkeypatch: Any
) -> None:
    monkeypatch.setattr(client.app.state.database, "check_connection", lambda: False)
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "service_unavailable"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]
    assert "traceback" not in response.text.lower()


def test_unhandled_error_is_safe(client: TestClient, app: FastAPI) -> None:
    async def boom() -> None:
        raise RuntimeError("secret sk-abcdef1234567890 and SQL SELECT * FROM users")

    app.add_api_route("/api/v1/_test_boom", boom, methods=["GET"], include_in_schema=False)
    response = client.get("/api/v1/_test_boom", headers={"X-Request-ID": "req-boom-12345678"})
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert body["error"]["request_id"] == "req-boom-12345678"
    assert response.headers["X-Request-ID"] == "req-boom-12345678"
    assert "sk-abcdef1234567890" not in response.text
    assert "SELECT * FROM users" not in response.text
    assert "Traceback" not in response.text


def test_cors_preflight_for_dev_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_request_metrics_are_recorded(client: TestClient) -> None:
    client.get("/api/v1/health")
    snapshot = client.app.state.metrics.snapshot()
    entry = snapshot["requests"]["GET /api/v1/health"]
    assert entry["count"] == 1
    assert entry["errors"] == 0
    assert entry["total_duration_ms"] >= 0


def test_docs_disabled_hides_openapi(app: FastAPI, test_settings: Any) -> None:
    disabled = test_settings.model_copy(update={"docs_enabled": False})
    from orion_api.main import create_app

    disabled_app = create_app(disabled)
    with TestClient(disabled_app) as disabled_client:
        assert disabled_client.get("/docs").status_code == 404
        assert disabled_client.get("/openapi.json").status_code == 404
