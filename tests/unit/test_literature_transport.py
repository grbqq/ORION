from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from orion_literature.errors import LiteratureProviderError
from orion_literature.transport import AsyncJsonTransport


class SleepRecorder:
    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)


def _transport(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    client: httpx.AsyncClient | None = None,
    sleeper: SleepRecorder | None = None,
    **kwargs: Any,
) -> tuple[AsyncJsonTransport, httpx.AsyncClient, SleepRecorder]:
    owned = client is None
    async_client = client or httpx.AsyncClient(transport=httpx.MockTransport(handler))
    sleep = sleeper or SleepRecorder()
    transport = AsyncJsonTransport(
        provider="openalex",
        http_client=async_client,
        sleep=sleep,
        rate_limit_interval_seconds=0.0,
        user_agent="ORION/test",
        **kwargs,
    )
    # The caller is responsible for closing async_client; return ownership info via
    # the tuple only to keep the helper simple.
    _ = owned
    return transport, async_client, sleep


@pytest.mark.asyncio
async def test_get_json_sets_headers_params_and_parses() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"results": [1, 2]})

    transport, client, _ = _transport(handler, timeout_seconds=12.0)
    async with client:
        payload = await transport.get_json(
            "https://api.openalex.org/works", params={"search": "orion", "per-page": 5}
        )
    assert payload == {"results": [1, 2]}
    request = captured[0]
    assert request.method == "GET"
    assert request.headers["user-agent"] == "ORION/test"
    assert request.headers["accept"] == "application/json"
    assert "search=orion" in str(request.url)
    assert "per-page=5" in str(request.url)


@pytest.mark.asyncio
async def test_429_retry_after_is_honoured() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"retry-after": "0.25"})
        return httpx.Response(200, json={"ok": True})

    sleeper = SleepRecorder()
    transport, client, _ = _transport(handler, sleeper=sleeper, max_retries=2)
    async with client:
        assert await transport.get_json("https://example.test/x") == {"ok": True}
    assert calls == 2
    assert sleeper.delays == [0.25]


@pytest.mark.asyncio
async def test_server_error_backoff_and_exhaustion() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"error": "internal details should not leak"})

    sleeper = SleepRecorder()
    transport, client, _ = _transport(
        handler,
        sleeper=sleeper,
        max_retries=2,
        retry_base_delay_seconds=0.25,
        retry_max_delay_seconds=1.0,
    )
    async with client:
        with pytest.raises(LiteratureProviderError) as exc_info:
            await transport.get_json("https://example.test/x")
    error = exc_info.value
    assert calls == 3
    assert sleeper.delays == [0.25, 0.5]
    assert error.reason == "unavailable"
    assert error.details["status_code"] == 503
    assert "internal details" not in str(error)
    assert "internal details" not in json.dumps(error.details)


@pytest.mark.asyncio
async def test_timeout_is_retried_then_succeeds() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json={"ok": True})

    sleeper = SleepRecorder()
    transport, client, _ = _transport(handler, sleeper=sleeper, max_retries=1)
    async with client:
        assert await transport.get_json("https://example.test/x") == {"ok": True}
    assert calls == 2
    assert len(sleeper.delays) == 1


@pytest.mark.asyncio
async def test_timeout_exhaustion_and_network_error() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    transport, client, _ = _transport(timeout, max_retries=0)
    async with client:
        with pytest.raises(LiteratureProviderError) as timeout_exc:
            await transport.get_json("https://example.test/x")
    assert timeout_exc.value.reason == "timeout"

    def connect(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    transport, client, _ = _transport(connect, max_retries=0)
    async with client:
        with pytest.raises(LiteratureProviderError) as network_exc:
            await transport.get_json("https://example.test/x")
    assert network_exc.value.reason == "network_error"


@pytest.mark.asyncio
async def test_client_errors_are_not_retried() -> None:
    calls = 0

    def not_found(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(404, json={"error": "nope"})

    sleeper = SleepRecorder()
    transport, client, _ = _transport(not_found, sleeper=sleeper)
    async with client:
        with pytest.raises(LiteratureProviderError) as exc_info:
            await transport.get_json("https://example.test/x")
    assert calls == 1
    assert sleeper.delays == []
    assert exc_info.value.reason == "not_found"
    assert exc_info.value.upstream_status == 404

    def bad_request(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "bad"})

    transport, client, _ = _transport(bad_request, sleeper=sleeper)
    async with client:
        with pytest.raises(LiteratureProviderError) as exc_info:
            await transport.get_json("https://example.test/x")
    assert exc_info.value.reason == "rejected"
    assert sleeper.delays == []


@pytest.mark.asyncio
async def test_invalid_json_is_reported_without_retry() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, content=b"not-json")

    transport, client, _ = _transport(handler, max_retries=2)
    async with client:
        with pytest.raises(LiteratureProviderError) as exc_info:
            await transport.get_json("https://example.test/x")
    assert calls == 1
    assert exc_info.value.reason == "invalid_response"


@pytest.mark.asyncio
async def test_injected_client_is_not_closed_by_transport() -> None:
    transport, client, _ = _transport(lambda request: httpx.Response(200, json={}))
    async with client:
        await transport.aclose()
        assert client.is_closed is False
