"""
Desktop host: voice I/O plus diagnostics. Conversation logic lives in
``girlfriend.services.orchestration_service.OrchestrationService``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional

from girlfriend.core.health_checker import HealthChecker
from girlfriend.core.memory_system import MemorySystem
from girlfriend.core.self_learner import SelfLearner
from girlfriend.core.vector_memory import VectorMemory
from girlfriend.core.voice_engine import VoiceEngine
from girlfriend.core.command_center import CommandCenter
from girlfriend.ai_models.model_router import ModelRouter
from girlfriend.plugins.plugin_manager import PluginManager
from girlfriend.services.event_bus import EventBus
from girlfriend.services.orchestration_service import (
    OrchestrationRequest,
    OrchestrationResponse,
    OrchestrationService,
)

logger = logging.getLogger(__name__)


@dataclass
class OrchestrationResult:
    """Legacy DTO for callers that still expect a dataclass (e.g. older tests)."""

    reply: str
    emotion: str
    source: str
    handled_by_command: bool
    router_provider: Optional[str] = None
    router_metadata: Optional[dict[str, Any]] = None


def _response_to_legacy(resp: OrchestrationResponse) -> OrchestrationResult:
    return OrchestrationResult(
        reply=resp.reply,
        emotion=resp.emotion,
        source=resp.source,
        handled_by_command=resp.handled_by_command,
        router_provider=resp.router_provider,
        router_metadata=resp.router_metadata,
    )


class AIOrchestrator:
    """
    Hosts ``VoiceEngine`` and ``OrchestrationService``.

    ``handle_text`` remains for the voice pipeline and backward compatibility;
    new UI code should prefer ``orchestration_service.process(...)``.
    """

    def __init__(
        self,
        *,
        memory: Optional[MemorySystem] = None,
        vector: Optional[VectorMemory] = None,
        router: Optional[ModelRouter] = None,
        voice: Optional[VoiceEngine] = None,
        commands: Optional[CommandCenter] = None,
        learner: Optional[SelfLearner] = None,
        health: Optional[HealthChecker] = None,
        plugin_manager: Optional[PluginManager] = None,
        event_bus: Optional[EventBus] = None,
        require_wake_word: bool = True,
        voice_enabled: bool = True,
        stt_engine: str = "auto",
        stt_language: str = "en-US",
        vosk_model_path: Optional[str] = None,
        tts_engine: str = "pyttsx3",
        tts_voice: str = "bn-BD-NabanitaNeural",
        wake_phrases: Optional[list[str]] = None,
        on_emotion: Optional[Callable[[str], None]] = None,
        on_tts_start: Optional[Callable[[str], None]] = None,
        on_tts_done: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.memory = memory or MemorySystem()
        self.vector = vector or VectorMemory()
        self.router = router or ModelRouter()
        self._voice_enabled = bool(voice_enabled)
        self.voice = voice or VoiceEngine(
            require_wake_word=require_wake_word,
            enable_microphone=voice_enabled,
            language=stt_language,
            stt_engine=stt_engine,
            vosk_model_path=vosk_model_path,
            tts_engine=tts_engine,
            tts_voice=tts_voice,
            wake_phrases=wake_phrases,
            on_tts_start=on_tts_start,
            on_tts_done=on_tts_done,
        )
        self.commands = commands or CommandCenter(self.memory)
        self.learner = learner or SelfLearner(self.memory)
        self.health = health or HealthChecker(self.memory)
        self._on_emotion = on_emotion
        self._plugins = plugin_manager

        self._orchestration = OrchestrationService(
            memory=self.memory,
            router=self.router,
            commands=self.commands,
            learner=self.learner,
            speak=self._speak_channel_inner,
            emit_emotion=self._emit_emotion if self._on_emotion else None,
            plugins=self._plugins,
            event_bus=event_bus,
            vector=self.vector,
        )

    @property
    def orchestration_service(self) -> OrchestrationService:
        """Primary API for typed / HTTP / worker callers."""
        return self._orchestration

    def _emit_emotion(self, emotion: str) -> None:
        if self._on_emotion:
            try:
                self._on_emotion(emotion)
            except Exception as exc:  # noqa: BLE001
                logger.debug("on_emotion callback failed: %s", exc, exc_info=True)

    def _speak_channel_inner(self, msg: str) -> None:
        cleaned = (msg or "").strip()
        if not cleaned or not self._voice_enabled:
            return
        self.voice.speak(cleaned, interrupt=True)

    def start_voice_pipeline(self) -> None:
        """Starts TTS worker and background listening routed through the service."""
        self.voice.start_services()
        self.voice.set_error_handler(
            lambda exc: logger.error("Voice pipeline listener error: %s", exc)
        )
        self.voice.start_background_listening(
            self._voice_dispatch,
            on_listener_error=lambda exc: logger.warning("Listener error: %s", exc),
        )

    def _voice_dispatch(self, text: str) -> None:
        """Voice thread: run orchestration (side effects include TTS)."""
        stripped = text.strip()
        if not stripped:
            return
        self._orchestration.process(OrchestrationRequest(text=stripped))

    def stop_voice_pipeline(self) -> None:
        self.voice.stop_background_listening()

    def shutdown(self) -> None:
        self.stop_voice_pipeline()
        self.voice.shutdown()

    def handle_text(self, text: str) -> OrchestrationResult:
        """Legacy entry point; delegates to ``OrchestrationService``."""
        stripped = text.strip()
        if not stripped:
            return OrchestrationResult("", "neutral", "empty", False)
        resp = self._orchestration.process(OrchestrationRequest(text=stripped))
        return _response_to_legacy(resp)

    def diagnostics(self) -> dict[str, Any]:
        return self.health.run_all_checks()
