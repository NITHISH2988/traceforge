"""Last-known-good order cache. Values are real prior reads, never invented."""

from __future__ import annotations

import time
from typing import Any


class LastKnownGoodCache:
    def __init__(self, *, ttl_s: float = 30.0) -> None:
        self.ttl_s = ttl_s
        self._items: dict[str, tuple[float, dict[str, Any]]] = {}

    def put(self, order_id: str, order: dict[str, Any]) -> None:
        self._items[order_id] = (time.monotonic(), dict(order))

    def get(self, order_id: str) -> dict[str, Any] | None:
        item = self._items.get(order_id)
        if item is None:
            return None
        stored_at, order = item
        if time.monotonic() - stored_at > self.ttl_s:
            return None
        labelled = dict(order)
        labelled["stale"] = True
        labelled["fresh"] = False
        labelled["source"] = "last_known_good"
        return labelled

    def clear(self) -> None:
        self._items.clear()


ORDER_CACHE = LastKnownGoodCache()
