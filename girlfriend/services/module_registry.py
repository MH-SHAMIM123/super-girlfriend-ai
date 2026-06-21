"""Unified registry for message plugins and dashboard modules."""

from __future__ import annotations

import importlib
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Optional, Tuple

from girlfriend.core.memory_system import MemorySystem
from girlfriend.plugins.plugin_manager import PluginContext, PluginManager, PluginReply

if TYPE_CHECKING:
    from girlfriend.services.event_bus import EventBus
    from girlfriend.ui.modules.base import DashboardModule

logger = logging.getLogger(__name__)

Handler = Callable[[PluginContext, str], Optional[Tuple[str, str]]]


@dataclass
class RegisteredHandler:
    module_id: str
    priority: int
    handler: Handler
    source_module: str


class ModuleRegistry:
    """
    Merges ``PluginManager`` message handlers with dashboard module registration,
    enable/disable, and entrypoint loading.
    """

    def __init__(self) -> None:
        self._plugins = PluginManager()
        self._handlers: list[RegisteredHandler] = []
        self._dashboard: dict[str, "DashboardModule"] = {}
        self._enabled: set[str] = set()
        self._priorities: dict[str, int] = {}

    @property
    def plugin_manager(self) -> PluginManager:
        return self._plugins

    def register_message_handler(
        self,
        module_id: str,
        priority: int,
        handler: Handler,
    ) -> None:
        source = getattr(handler, "__module__", module_id)
        self._handlers.append(
            RegisteredHandler(module_id, priority, handler, source)
        )
        self._handlers.sort(key=lambda item: item.priority)
        self._priorities[module_id] = priority
        self._enabled.add(module_id)
        self._plugins.register_message_handler(priority, self._wrap_handler(module_id, handler))

    def _wrap_handler(self, module_id: str, handler: Handler) -> Handler:
        def _wrapped(ctx: PluginContext, text: str) -> Optional[Tuple[str, str]]:
            if module_id not in self._enabled:
                return None
            return handler(ctx, text)

        _wrapped.__module__ = getattr(handler, "__module__", module_id)
        _wrapped.__name__ = getattr(handler, "__name__", "handler")
        return _wrapped

    def register_dashboard_module(self, module: "DashboardModule") -> None:
        self._dashboard[module.module_id] = module
        self._enabled.add(module.module_id)
        self._priorities.setdefault(module.module_id, 100)

    def unregister_dashboard_module(self, module_id: str) -> None:
        mod = self._dashboard.pop(module_id, None)
        if mod is not None:
            mod.shutdown()

    def dashboard_modules(self) -> dict[str, "DashboardModule"]:
        return dict(self._dashboard)

    def set_enabled(self, module_id: str, enabled: bool) -> None:
        if enabled:
            self._enabled.add(module_id)
        else:
            self._enabled.discard(module_id)

    def is_enabled(self, module_id: str) -> bool:
        return module_id in self._enabled

    def list_handlers(self) -> tuple[RegisteredHandler, ...]:
        return tuple(self._handlers)

    def list_module_status(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        for h in self._handlers:
            if h.module_id in seen:
                continue
            seen.add(h.module_id)
            rows.append(
                {
                    "module_id": h.module_id,
                    "priority": h.priority,
                    "source": h.source_module,
                    "enabled": self.is_enabled(h.module_id),
                    "kind": "message",
                }
            )
        for mid, mod in self._dashboard.items():
            rows.append(
                {
                    "module_id": mid,
                    "priority": self._priorities.get(mid, 100),
                    "source": type(mod).__name__,
                    "enabled": self.is_enabled(mid),
                    "kind": "dashboard",
                }
            )
        return rows

    def process_message(self, ctx: PluginContext, text: str) -> Optional[PluginReply]:
        return self._plugins.process_message(ctx, text)

    def load_entrypoint(self, module_name: str, attr: str = "register") -> None:
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            logger.error("Could not import module %s: %s", module_name, exc)
            return
        fn = getattr(module, attr, None)
        if not callable(fn):
            logger.error("Module %s missing callable %s", module_name, attr)
            return
        try:
            fn(self)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Module %s register() failed: %s", module_name, exc)

    def load_builtin_examples(self) -> None:
        self.load_entrypoint("girlfriend.plugins.examples.weather_plugin")
        self.load_entrypoint("girlfriend.plugins.examples.news_plugin")

    def load_dashboard_modules(self) -> None:
        for name in (
            "girlfriend.ui.modules.avatar",
            "girlfriend.ui.modules.chat",
            "girlfriend.ui.modules.telemetry",
            "girlfriend.ui.modules.system_health",
            "girlfriend.ui.modules.control_surface",
            "girlfriend.ui.modules.command_hierarchy",
            "girlfriend.ui.modules.memory",
            "girlfriend.ui.modules.whatsapp",
            "girlfriend.ui.modules.smart_home",
        ):
            self.load_entrypoint(name)

    def shutdown(self) -> None:
        for mod in list(self._dashboard.values()):
            try:
                mod.shutdown()
            except Exception as exc:  # noqa: BLE001
                logger.debug("Module shutdown failed: %s", exc)
