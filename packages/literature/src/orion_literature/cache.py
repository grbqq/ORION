"""Small in-process TTL cache for scholarly search pages.

The initial deployment is single-node. This cache is process-local and lost on
restart; it is not a persistent or distributed cache. Failed provider requests are
never cached.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable, Hashable

from orion_literature.models import SearchPage


class SearchCache:
    def __init__(
        self,
        *,
        ttl_seconds: float = 900.0,
        max_entries: int = 256,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._clock = clock
        self._entries: OrderedDict[Hashable, tuple[float, SearchPage]] = OrderedDict()

    def get(self, key: Hashable) -> SearchPage | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires_at, page = entry
        if self._clock() >= expires_at:
            del self._entries[key]
            return None
        self._entries.move_to_end(key)
        return page

    def set(self, key: Hashable, page: SearchPage) -> None:
        self._entries[key] = (self._clock() + self._ttl_seconds, page)
        self._entries.move_to_end(key)
        while len(self._entries) > self._max_entries:
            self._entries.popitem(last=False)

    def clear(self) -> None:
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)
