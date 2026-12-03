"""Tiny in-process TTL cache shared by the GenCC service read paths."""

from __future__ import annotations

import copy
import time
from typing import Any


class TTLCache:
    """Tiny insertion-ordered TTL cache (disabled when maxsize <= 0)."""

    def __init__(self, maxsize: int, ttl: int) -> None:
        self._maxsize = maxsize
        self._ttl = ttl
        self._store: dict[str, tuple[float, dict[str, Any]]] = {}

    def get(self, key: str) -> dict[str, Any] | None:
        if self._maxsize <= 0:
            return None
        item = self._store.get(key)
        if item is None:
            return None
        expires_at, value = item
        if expires_at < time.monotonic():
            self._store.pop(key, None)
            return None
        return copy.deepcopy(value)

    def put(self, key: str, value: dict[str, Any]) -> None:
        if self._maxsize <= 0:
            return
        if len(self._store) >= self._maxsize:
            self._store.pop(next(iter(self._store)), None)
        self._store[key] = (time.monotonic() + self._ttl, copy.deepcopy(value))
