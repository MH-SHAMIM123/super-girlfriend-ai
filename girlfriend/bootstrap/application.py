"""Non-Qt application composition root."""

from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass
from typing import Any, Callable, Optional

from girlfriend.core.ai_orchestrator import AIOrchestrator
from girlfriend.core.health_checker import HealthChecker
from girlfriend.core.memory_system import MemorySystem
from girlfriend.services.control_registry import ControlRegistry
from girlfriend.services.event_bus import EventBus
from girlfriend.services.event_tap import EventTap
from girlfriend.services.events import (
    AssistantResponseGenerated,
    CommandExecuted,
    EmotionChanged,
    MessageReceived,
    ModuleStateChanged,
    OrchestrationModeChanged,
    PipelineTraceRecorded,
    SystemHealthAlert,
    TelemetryUpdated,
)
from girlfriend.services.health_probe import HealthProbe
from girlfriend.services.module_registry import ModuleRegistry
from girlfriend.services.orchestration_service import OrchestrationRequest
from girlfriend.services.telemetry_store import TelemetryStore
from girlfriend.utils.config_manager import ConfigManager

logger = logging.getLogger(__name__)


def _warm_llm_backends(router) -> None:
    """Try Ollama auto-start and refresh provider cache without blocking UI."""
    try:
        from girlfriend.ai_models.ollama_starter import ensure_ollama_running

        if ensure_ollama_running():
            router.invalidate_local_cache()
            logger.info("Ollama is reachable after warmup.")
    except Exception as exc:  # noqa: BLE001
        logger.debug("LLM warmup skipped: %s", exc)


_EVENT_TYPES = (
    MessageReceived,
    AssistantResponseGenerated,
    CommandExecuted,
    EmotionChanged,
    SystemHealthAlert,
    TelemetryUpdated,
    PipelineTraceRecorded,
    ModuleStateChanged,
    OrchestrationModeChanged,
)


@dataclass
class ApplicationBootstrap:
    """
    Wires the non-UI object graph: event bus, module registry, orchestrator,
    telemetry, and health probing.
    """

    config: ConfigManager
    event_bus: EventBus
    module_registry: ModuleRegistry
    control_registry: ControlRegistry
    telemetry_store: TelemetryStore
    event_tap: EventTap
    health_probe: HealthProbe
    orchestrator: AIOrchestrator

    @classmethod
    def create(
        cls,
        config: Optional[ConfigManager] = None,
        *,
        on_tts_start: Optional[Callable[[str], None]] = None,
        on_tts_done: Optional[Callable[[str], None]] = None,
    ) -> "ApplicationBootstrap":
        cfg = config or ConfigManager()
        cfg.ensure_canonical_theme()
        bus = EventBus()
        control = ControlRegistry()
        registry = ModuleRegistry()
        registry.load_builtin_examples()
        registry.load_dashboard_modules()

        tap = EventTap()
        tap.attach(bus, _EVENT_TYPES)

        memory = MemorySystem()
        from girlfriend.ai_models.persona import ensure_girlfriend_profile
        from girlfriend.core.vector_memory import VectorMemory

        ensure_girlfriend_profile(memory)
        vector = VectorMemory()
        vector.backfill(memory)
        health = HealthChecker(memory=memory, vector=vector)
        telemetry = TelemetryStore(event_bus=bus, control=control, health=health)
        probe = HealthProbe(event_bus=bus, health=health, interval_sec=60.0)

        orchestrator = AIOrchestrator(
            memory=memory,
            vector=vector,
            require_wake_word=cfg.get_bool("require_wake_word", False),
            voice_enabled=cfg.get_bool("voice_enabled", True),
            stt_engine=str(cfg.get("stt_engine", "auto")),
            stt_language=str(cfg.get("stt_language", "bn-BD")),
            vosk_model_path=(
                os.environ.get("VOSK_MODEL_PATH")
                or cfg.get("vosk_model_path")
                or None
            ),
            tts_engine=str(cfg.get("tts_engine", "edge")),
            tts_voice=str(cfg.get("tts_voice", "bn-BD-NabanitaNeural")),
            wake_phrases=cfg.get("wake_phrases"),
            plugin_manager=registry.plugin_manager,
            event_bus=bus,
            on_emotion=None,
            on_tts_start=on_tts_start,
            on_tts_done=on_tts_done,
            health=health,
        )
        health.attach_router(orchestrator.router)
        orchestrator.orchestration_service.attach_control_registry(control)
        orchestrator.orchestration_service.attach_module_registry(registry)
        orchestrator.router.set_provider_gate(control.is_provider_enabled)

        threading.Thread(
            target=_warm_llm_backends,
            args=(orchestrator.router,),
            name="LLMWarmup",
            daemon=True,
        ).start()

        return cls(
            config=cfg,
            event_bus=bus,
            module_registry=registry,
            control_registry=control,
            telemetry_store=telemetry,
            event_tap=tap,
            health_probe=probe,
            orchestrator=orchestrator,
        )

    def start_background_services(self) -> None:
        self.telemetry_store.start()
        self.health_probe.start()

    def process_message(self, text: str) -> None:
        self.orchestrator.orchestration_service.process(OrchestrationRequest(text=text))

    def diagnostics(self) -> dict[str, Any]:
        return self.orchestrator.diagnostics()

    def start_voice(self) -> None:
        self.orchestrator.start_voice_pipeline()

    def stop_voice(self) -> None:
        self.orchestrator.stop_voice_pipeline()

    def shutdown(self) -> None:
        self.health_probe.stop()
        self.telemetry_store.stop()
        self.module_registry.shutdown()
        self.orchestrator.shutdown()
