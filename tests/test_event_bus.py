"""EventBus pub/sub contract tests."""

from __future__ import annotations

from girlfriend.services.event_bus import EventBus
from girlfriend.services.events import EmotionChanged, MessageReceived


def test_event_bus_delivers_to_subscriber() -> None:
    bus = EventBus()
    received: list[str] = []

    bus.subscribe(EmotionChanged, lambda ev: received.append(ev.new_emotion))
    bus.publish(EmotionChanged(new_emotion="happy"))

    assert received == ["happy"]


def test_event_bus_isolates_subscriber_failures() -> None:
    bus = EventBus()
    ok: list[str] = []

    def _bad(_ev: object) -> None:
        raise RuntimeError("boom")

    bus.subscribe(MessageReceived, _bad)
    bus.subscribe(MessageReceived, lambda ev: ok.append(ev.content))
    bus.publish(MessageReceived(sender="user", content="hi"))

    assert ok == ["hi"]
