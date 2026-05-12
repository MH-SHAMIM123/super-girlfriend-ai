"""
Central coordinator wiring voice capture, deterministic commands, memory, and
multi-model generation together.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Any, Callable, Optional

from girlfriend.ai_models.model_router import ModelRouter, RouterResult
from girlfriend.commands import girlfriend_emotions
from girlfriend.core.command_center import CommandCenter, CommandResult
from girlfriend.core.health_checker import HealthChecker
from girlfriend.core.memory_system import MemorySystem
from girlfriend.core.self_learner import SelfLearner
from girlfriend.core.voice_engine import VoiceEngine
from girlfriend.plugins.plugin_manager import PluginContext, PluginManager

logger = logging.getLogger(__name__)


@dataclass
class OrchestrationResult:
    reply: str
    emotion: str
    source: str
    handled_by_command: bool
    router_provider: Optional[str] = None
    router_metadata: Optional[dict[str, Any]] = None


class AIOrchestrator:
    """
    End-to-end loop:
    1. Self-learner feedback utterances short-circuit to reinforcement replies.
    2. ``CommandCenter`` executes structured automations.
    3. ``ModelRouter`` handles open-ended chat with provider fallbacks.
    4. ``MemorySystem`` persists every exchange for continuity.
    """

    def __init__(
        self,
        *,
        memory: Optional[MemorySystem] = None,
        router: Optional[ModelRouter] = None,
        voice: Optional[VoiceEngine] = None,
        commands: Optional[CommandCenter] = None,
        learner: Optional[SelfLearner] = None,
        health: Optional[HealthChecker] = None,
        plugin_manager: Optional[PluginManager] = None,
        require_wake_word: bool = True,
        on_emotion: Optional[Callable[[str], None]] = None,
        on_tts_start: Optional[Callable[[str], None]] = None,
        on_tts_done: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.memory = memory or MemorySystem()
        self.router = router or ModelRouter()
        self.voice = voice or VoiceEngine(
            require_wake_word=require_wake_word,
            on_tts_start=on_tts_start,
            on_tts_done=on_tts_done,
        )
        self.commands = commands or CommandCenter(self.memory)
        self.learner = learner or SelfLearner(self.memory)
        self.health = health or HealthChecker(self.memory)
        self._on_emotion = on_emotion
        self._handle_lock = threading.RLock()
        self._plugins = plugin_manager

    def _emit_emotion(self, emotion: str) -> None:
        if self._on_emotion:
            try:
                self._on_emotion(emotion)
            except Exception as exc:  # noqa: BLE001
                logger.debug("on_emotion callback failed: %s", exc, exc_info=True)

    def _speak_channel(self) -> Callable[[str], None]:
        def _inner(msg: str) -> None:
            cleaned = (msg or "").strip()
            if not cleaned:
                return
            self.voice.speak(cleaned)

        return _inner

    def start_voice_pipeline(self) -> None:
        """Starts TTS worker and background listening routed through ``handle_text``."""
        self.voice.start_services()
        self.voice.set_error_handler(
            lambda exc: logger.error("Voice pipeline listener error: %s", exc)
        )
        self.voice.start_background_listening(
            self.handle_text,
            on_listener_error=lambda exc: logger.error("Listener error: %s", exc),
        )

    def stop_voice_pipeline(self) -> None:
        self.voice.stop_background_listening()

    def shutdown(self) -> None:
        self.stop_voice_pipeline()
        self.voice.shutdown()

    def handle_text(self, text: str) -> OrchestrationResult:
        stripped = text.strip()
        if not stripped:
            return OrchestrationResult("", "neutral", "empty", False)

        with self._handle_lock:
            return self._handle_text_core(stripped)

    def _handle_text_core(self, stripped: str) -> OrchestrationResult:
        feedback_reply = self.learner.maybe_handle_feedback_utterance(stripped)
        if feedback_reply is not None:
            emotion = girlfriend_emotions.EMOTION_HAPPY
            if "sorry" in feedback_reply.lower():
                emotion = girlfriend_emotions.EMOTION_LISTENING
            self._emit_emotion(emotion)
            self.memory.add_conversation(stripped, feedback_reply, emotion)
            self.learner.record_exchange(stripped, feedback_reply)
            self.voice.speak(feedback_reply)
            return OrchestrationResult(
                reply=feedback_reply,
                emotion=emotion,
                source="feedback",
                handled_by_command=True,
            )

        if self._plugins is not None:
            ctx = PluginContext(self.memory, self._speak_channel())
            plugin_hit = self._plugins.process_message(ctx, stripped)
            if plugin_hit is not None:
                reply, emotion, module = plugin_hit
                self._emit_emotion(emotion)
                self.memory.add_conversation(stripped, reply, emotion)
                self.learner.record_exchange(stripped, reply)
                self.voice.speak(reply)
                return OrchestrationResult(
                    reply=reply,
                    emotion=emotion,
                    source=f"plugin:{module}",
                    handled_by_command=True,
                )

        speak_fn = self._speak_channel()
        cmd: CommandResult = self.commands.dispatch(stripped, speak_fn)
        if cmd.handled:
            self._emit_emotion(cmd.emotion)
            reply_text = cmd.reply.strip() or "Done."
            self.memory.add_conversation(stripped, reply_text, cmd.emotion)
            self.learner.record_exchange(stripped, reply_text)
            self.voice.speak(reply_text)
            return OrchestrationResult(
                reply=reply_text,
                emotion=cmd.emotion,
                source=cmd.source,
                handled_by_command=True,
            )

        tone_hint = self.learner.tone_hint_for_prompt()
        system_lines = [
            "You are Super Girlfriend, a warm, witty, PG-13 voice assistant.",
            f"The user's preferred name is {self.commands.build_context(speak_fn).profile_name}.",
        ]
        if tone_hint:
            system_lines.append(tone_hint)
        system_prompt = "\n".join(system_lines)

        emotion = girlfriend_emotions.classify_user_message(stripped)
        self._emit_emotion(emotion)

        try:
            routed: RouterResult = self.router.generate(
                stripped,
                system=system_prompt,
                temperature=0.72 if emotion == girlfriend_emotions.EMOTION_LOVING else 0.65,
                max_tokens=900,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Model routing failed: %s", exc)
            fallback = (
                "I hit a snag talking to the cloud models. "
                "Double-check your API keys or start Ollama, then try again."
            )
            self.memory.add_conversation(stripped, fallback, girlfriend_emotions.EMOTION_SAD)
            self.learner.record_exchange(stripped, fallback)
            self.voice.speak(fallback)
            return OrchestrationResult(
                reply=fallback,
                emotion=girlfriend_emotions.EMOTION_SAD,
                source="llm_error",
                handled_by_command=False,
            )

        reply = (routed.text or "").strip()
        if not reply:
            reply = "I did not get any text back from the model. Try again or check your API keys."
        self.memory.add_conversation(stripped, reply, emotion)
        self.learner.record_exchange(stripped, reply)
        self.voice.speak(reply)
        return OrchestrationResult(
            reply=reply,
            emotion=emotion,
            source="llm",
            handled_by_command=False,
            router_provider=routed.provider,
            router_metadata=routed.metadata,
        )

    def diagnostics(self) -> dict[str, Any]:
        return self.health.run_all_checks()
