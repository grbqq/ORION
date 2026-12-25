from __future__ import annotations

from orion_infrastructure.observability.metrics import MetricsRegistry


def test_records_requests_and_average() -> None:
    metrics = MetricsRegistry()
    metrics.record_request("GET", "/api/v1/health", 200, 10.0)
    metrics.record_request("GET", "/api/v1/health", 500, 30.0)
    snapshot = metrics.snapshot()
    entry = snapshot["requests"]["GET /api/v1/health"]
    assert entry["count"] == 2
    assert entry["errors"] == 1
    assert entry["average_duration_ms"] == 20.0
    assert entry["total_duration_ms"] == 40.0


def test_failures_and_reset() -> None:
    metrics = MetricsRegistry()
    metrics.increment("model_calls", 3)
    metrics.record_failure("provider_timeout")
    snapshot = metrics.snapshot()
    assert snapshot["counters"]["model_calls"] == 3
    assert snapshot["failures"]["provider_timeout"] == 1
    metrics.reset()
    empty = metrics.snapshot()
    assert empty["counters"] == {}
    assert empty["failures"] == {}
    assert empty["requests"] == {}
