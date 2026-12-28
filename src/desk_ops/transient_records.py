"""Bounded, process-lifetime record buffers for price-derived analysis and decision records.

Analysis history and trade-decision records embed Kite-derived prices (closes, levels, VWAP).
Under the owner-approved conservative policy they are not written to disk; they live here for
the life of the engine process and are lost on restart. Buffers are keyed by namespace and the
journal path the caller passes, so separate engines or tests never share records.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any, Hashable

DEFAULT_CAPACITY = 500


class TransientRecordBuffer:
    """Insertion-ordered, deduplicating, bounded buffer (oldest evicted first)."""

    def __init__(self, capacity: int = DEFAULT_CAPACITY) -> None:
        self.capacity = max(1, int(capacity))
        self._items: OrderedDict[Hashable, Any] = OrderedDict()
        self._lock = threading.Lock()

    def add(self, key: Hashable, record: Any) -> bool:
        with self._lock:
            if key in self._items:
                return False
            self._items[key] = record
            while len(self._items) > self.capacity:
                self._items.popitem(last=False)
            return True

    def latest(self, limit: int) -> tuple[Any, ...]:
        with self._lock:
            values = list(self._items.values())
        return tuple(reversed(values[-max(1, int(limit)):]))

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)


_BUFFERS: dict[tuple[str, str], TransientRecordBuffer] = {}
_BUFFERS_LOCK = threading.Lock()


def buffer_for(namespace: str, journal_path: Any) -> TransientRecordBuffer:
    key = (namespace, str(journal_path))
    with _BUFFERS_LOCK:
        buf = _BUFFERS.get(key)
        if buf is None:
            buf = _BUFFERS[key] = TransientRecordBuffer()
        return buf


def clear_all() -> None:
    """Drop every buffer (tests only)."""
    with _BUFFERS_LOCK:
        _BUFFERS.clear()


__all__ = ["TransientRecordBuffer", "buffer_for", "clear_all"]
