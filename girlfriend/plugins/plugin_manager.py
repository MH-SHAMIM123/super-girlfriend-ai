"""
Discovers and dispatches plugin hooks for Super Girlfriend.
"""

from __future__ import annotations

import importlib
import logging
from typing import Callable, Optional, Protocol, Tuple

from girlfriend.core.memory_system import MemorySystem

logger = logging.getLogger(__name__)

PluginReply = Tuple[str, str, str]


class PluginContext:
    """Runtime handles exposed to plugins."""

    def __init__(self, memory: MemorySystem, speak: Callable[[str], None]) -> None:
        self.memory = memory
        self.speak = speak


class MessagePlugin(Protocol):
    priority: int

    def handle_message(self, ctx: PluginContext, text: str) -> Optional[Tuple[str, str]]:
        """Return (reply, emotion) or None if not handled."""


class PluginManager:
    """Registers message handlers and optional startup hooks."""

    def __init__(self) -> None:
        self._handlers: list[tuple[int, Callable[[PluginContext, str], Optional[Tuple[str, str]]]]] = []

    def register_message_handler(
        self,
        priority: int,
        handler: Callable[[PluginContext, str], Optional[Tuple[str, str]]],
    ) -> None:
        self._handlers.append((priority, handler))
        self._handlers.sort(key=lambda item: item[0])

    def process_message(self, ctx: PluginContext, text: str) -> Optional[PluginReply]:
        for _, handler in self._handlers:
            try:
                result = handler(ctx, text)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Plugin handler failed: %s", exc)
                continue
            if result is None:
                continue
            reply, emotion = result
            if not str(reply).strip():
                continue
            return str(reply).strip(), str(emotion), handler.__module__
        return None

    def load_entrypoint(self, module_name: str, attr: str = "register") -> None:
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            logger.error("Could not import plugin %s: %s", module_name, exc)
            return
        fn = getattr(module, attr, None)
        if not callable(fn):
            logger.error("Plugin %s missing callable %s", module_name, attr)
            return
        try:
            fn(self)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Plugin %s register() failed: %s", module_name, exc)

    def load_builtin_examples(self) -> None:
        self.load_entrypoint("girlfriend.plugins.examples.weather_plugin")
        self.load_entrypoint("girlfriend.plugins.examples.news_plugin")
