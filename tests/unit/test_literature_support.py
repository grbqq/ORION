from __future__ import annotations

import pytest

from orion_literature.cache import SearchCache
from orion_literature.models import SearchPage, SourceMetadata
from orion_literature.transport import AsyncIntervalLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _page(provider: str = "openalex", title: str = "Title") -> SearchPage:
    return SearchPage(
        provider=provider,
        sources=[SourceMetadata(provider=provider, title=title)],
    )


def test_cache_returns_until_expiry() -> None:
    clock = FakeClock()
    cache = SearchCache(ttl_seconds=10.0, max_entries=2, clock=clock.monotonic)
    key = ("openalex", "query", 10, None, None)
    cache.set(key, _page())
    assert cache.get(key) is not None
    clock.now = 9.9
    assert cache.get(key) is not None
    clock.now = 10.0
    assert cache.get(key) is None
    assert len(cache) == 0


def test_cache_evicts_least_recently_used() -> None:
    cache = SearchCache(ttl_seconds=100.0, max_entries=2)
    cache.set("a", _page())
    cache.set("b", _page())
    assert cache.get("a") is not None
    cache.set("c", _page())
    assert cache.get("b") is None
    assert cache.get("a") is not None
    assert cache.get("c") is not None


def test_cache_validates_arguments() -> None:
    with pytest.raises(ValueError):
        SearchCache(ttl_seconds=0)
    with pytest.raises(ValueError):
        SearchCache(max_entries=0)


def test_cache_clear() -> None:
    cache = SearchCache()
    cache.set("a", _page())
    cache.clear()
    assert len(cache) == 0


@pytest.mark.asyncio
async def test_rate_limiter_spaces_requests() -> None:
    clock = FakeClock()
    limiter = AsyncIntervalLimiter(0.5, sleep=clock.sleep, monotonic=clock.monotonic)
    await limiter.wait()
    assert clock.sleeps == []
    clock.now = 0.1
    await limiter.wait()
    assert clock.sleeps == [0.4]
    clock.now = 0.7
    await limiter.wait()
    assert clock.sleeps == pytest.approx([0.4, 0.3])


@pytest.mark.asyncio
async def test_rate_limiter_disabled_does_not_sleep() -> None:
    clock = FakeClock()
    limiter = AsyncIntervalLimiter(0.0, sleep=clock.sleep, monotonic=clock.monotonic)
    await limiter.wait()
    await limiter.wait()
    assert clock.sleeps == []
