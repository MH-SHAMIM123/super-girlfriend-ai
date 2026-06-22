"""Thread-safe control plane for manual override and provider gates."""

from __future__ import annotations

import threading
from typing import Optional

from girlfriend.domain.modes import OrchestrationMode


class ControlRegistry:
    """
    Central control surface state: orchestration mode, module disable list,
    and per-provider API gates.
    """

    _PROVIDERS = ("ollama", "groq", "gemini", "openai", "claude")

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._mode = OrchestrationMode.AUTOPILOT
        self._disabled_modules: set[str] = set()
        self._provider_enabled: dict[str, bool] = {p: True for p in self._PROVIDERS}
        self._pipeline_stage = "idle"
        self._last_provider = ""

    @property
    def mode(self) -> OrchestrationMode:
        with self._lock:
            return self._mode

    def set_mode(self, mode: OrchestrationMode) -> None:
        with self._lock:
            self._mode = mode

    def is_module_enabled(self, module_id: str) -> bool:
        with self._lock:
            return module_id not in self._disabled_modules

    def set_module_enabled(self, module_id: str, enabled: bool) -> None:
        with self._lock:
            if enabled:
                self._disabled_modules.discard(module_id)
            else:
                self._disabled_modules.add(module_id)

    def disabled_modules(self) -> frozenset[str]:
        with self._lock:
            return frozenset(self._disabled_modules)

    def is_provider_enabled(self, provider: str) -> bool:
        key = provider.lower().strip()
        with self._lock:
            return self._provider_enabled.get(key, True)

    def set_provider_enabled(self, provider: str, enabled: bool) -> None:
        key = provider.lower().strip()
        with self._lock:
            self._provider_enabled[key] = enabled

    def provider_states(self) -> dict[str, bool]:
        with self._lock:
            return dict(self._provider_enabled)

    def set_pipeline_stage(self, stage: str) -> None:
        with self._lock:
            self._pipeline_stage = stage

    def pipeline_stage(self) -> str:
        with self._lock:
            return self._pipeline_stage

    def set_last_provider(self, provider: Optional[str]) -> None:
        with self._lock:
            self._last_provider = provider or ""

    def last_provider(self) -> str:
        with self._lock:
            return self._last_provider

    def llm_allowed(self) -> bool:
        with self._lock:
            return self._mode == OrchestrationMode.AUTOPILOT
