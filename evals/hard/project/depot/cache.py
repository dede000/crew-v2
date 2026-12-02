"""A small time-to-live cache."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from depot.clock import Clock

MISSING = object()


class TTLCache:
    def __init__(self, ttl_s: float, clock: Clock) -> None:
        self._ttl = timedelta(seconds=ttl_s)
        self._clock = clock
        self._items: dict[str, tuple[Any, Any]] = {}

    def get(self, key: str) -> Any:
        found = self._items.get(key)
        if found is None:
            return MISSING
        value, expires = found
        if self._clock.now() >= expires:
            del self._items[key]
            return MISSING
        return value

    def put(self, key: str, value: Any) -> None:
        self._items[key] = (value, self._clock.now() + self._ttl)

    def invalidate(self, key: str) -> None:
        self._items.pop(key, None)
