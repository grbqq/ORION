"""In-process request and failure counters.

The initial deployment is single-node. These counters are intentionally process-local
and are not a substitute for a production metrics backend. They are exposed only to
authenticated callers in the API and are never sent off-machine.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class RequestMetric:
    count: int = 0
    errors: int = 0
    total_duration_ms: float = 0.0

    @property
    def average_duration_ms(self) -> float:
        return round(self.total_duration_ms / self.count, 3) if self.count else 0.0


class MetricsRegistry:
    """Thread-safe, bounded process metrics."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, int] = {}
        self._failures: dict[str, int] = {}
        self._requests: dict[str, RequestMetric] = {}

    def record_request(self, method: str, route: str, status_code: int, duration_ms: float) -> None:
        key = f"{method.upper()} {route}"
        with self._lock:
            current = self._requests.get(key, RequestMetric())
            self._requests[key] = RequestMetric(
                count=current.count + 1,
                errors=current.errors + (1 if status_code >= 500 else 0),
                total_duration_ms=current.total_duration_ms + max(duration_ms, 0.0),
            )

    def increment(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[name] = self._counters.get(name, 0) + amount

    def record_failure(self, operation: str) -> None:
        with self._lock:
            self._failures[operation] = self._failures.get(operation, 0) + 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "requests": {
                    key: {
                        "count": value.count,
                        "errors": value.errors,
                        "total_duration_ms": round(value.total_duration_ms, 3),
                        "average_duration_ms": value.average_duration_ms,
                    }
                    for key, value in sorted(self._requests.items())
                },
                "counters": dict(sorted(self._counters.items())),
                "failures": dict(sorted(self._failures.items())),
                "scope": "process-local",
            }

    def reset(self) -> None:
        with self._lock:
            self._counters.clear()
            self._failures.clear()
            self._requests.clear()
