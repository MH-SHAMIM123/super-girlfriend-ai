"""Captures all EventBus deliveries into a thread-safe ring buffer."""

from __future__ import annotations

import threading
from collections import deque
from typing import Any, Deque, Type

from girlfriend.services.events import EventLogEntry, utc_now


class EventTap:
    """Subscribes to every registered event type and records summaries."""

    def __init__(self, capacity: int = 500) -> None:
        self._capacity = max(50, capacity)
        self._lock = threading.Lock()
        self._buffer: Deque[EventLogEntry] = deque(maxlen=self._capacity)
        self._subscribed: set[Type[Any]] = set()

    def attach(self, bus: Any, event_types: tuple[Type[Any], ...]) -> None:
        for et in event_types:
            if et in self._subscribed:
                continue
            self._subscribed.add(et)
            bus.subscribe(et, lambda ev, _et=et: self._record(_et, ev))

    def _record(self, event_type: Type[Any], event: object) -> None:
        summary = str(event)
        if len(summary) > 240:
            summary = summary[:237] + "..."
        entry = EventLogEntry(
            timestamp=utc_now(),
            event_type=getattr(event_type, "__name__", str(event_type)),
            summary=summary,
        )
        with self._lock:
            self._buffer.append(entry)

    def recent(self, limit: int = 100) -> tuple[EventLogEntry, ...]:
        with self._lock:
            items = list(self._buffer)
        return tuple(items[-limit:])
