"""
Thread-safe synchronous event bus (pub/sub).

Subscribers run on the publisher's thread unless they marshal work themselves
(e.g. Qt ``pyqtSignal`` from a ``QObject`` owned by the GUI thread).
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from typing import Any, Callable, DefaultDict, List, Type

logger = logging.getLogger(__name__)

Subscriber = Callable[[Any], None]


class EventBus:
    """
    In-process pub/sub: ``publish`` invokes subscribers for ``type(event)``.

    Each subscriber is isolated: failures are logged and do not affect others
    or the publisher's control flow.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subs: DefaultDict[Type[Any], List[Subscriber]] = defaultdict(list)

    def subscribe(self, event_type: Type[Any], callback: Subscriber) -> None:
        """Register *callback* to receive instances of *event_type* (exact match)."""
        with self._lock:
            self._subs[event_type].append(callback)
        logger.debug("EventBus: subscribed to %s", getattr(event_type, "__name__", event_type))

    def publish(self, event: object) -> None:
        """Deliver *event* to all subscribers registered for its concrete type."""
        et = type(event)
        with self._lock:
            subs = list(self._subs.get(et, ()))
        if not subs:
            logger.debug("EventBus: publish %s (no subscribers)", et.__name__)
            return
        logger.debug("EventBus: publish %s -> %d subscriber(s)", et.__name__, len(subs))
        for cb in subs:
            try:
                cb(event)
            except Exception as exc:  # noqa: BLE001
                logger.exception(
                    "EventBus: subscriber %r failed for event %s: %s",
                    getattr(cb, "__name__", repr(cb)),
                    et.__name__,
                    exc,
                )
