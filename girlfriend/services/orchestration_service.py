"""
Conversation orchestration: feedback, plugins, commands, LLM routing, persistence.

Transport-agnostic: no PyQt imports. Callers inject ``speak`` and optional
``emit_emotion``; optional ``EventBus`` decouples observers (UI, logging, ERP).
"""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Any, Callable, Optional

from pydantic import BaseModel, ConfigDict, Field

from girlfriend.ai_models.model_router import SUPER_GIRLFRIEND_SYSTEM_PROMPT, ModelRouter, RouterResult
from girlfriend.commands import girlfriend_emotions
from girlfriend.core.command_center import CommandCenter, CommandResult
from girlfriend.core.memory_system import MemorySystem
from girlfriend.core.security import ProcessRateLimiter
from girlfriend.core.self_learner import SelfLearner
from girlfriend.plugins.plugin_manager import PluginContext, PluginManager

if TYPE_CHECKING:
    from girlfriend.services.event_bus import EventBus

from girlfriend.services.events import (
    AssistantResponseGenerated,
    CommandExecuted,
    EmotionChanged,
    MessageReceived,
)

logger = logging.getLogger(__name__)


class OrchestrationRequest(BaseModel):
    """Inbound user text for one orchestration turn."""

    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(default="", description="Raw user utterance")


class OrchestrationResponse(BaseModel):
    """Structured outcome of one orchestration turn (API-stable fields)."""

    model_config = ConfigDict(frozen=False)
    reply: str
    emotion: str
    source: str
    handled_by_command: bool
    router_provider: Optional[str] = None
    router_metadata: Optional[dict[str, Any]] = None


class OrchestrationService:
    """
    Core turn pipeline: self-learner → plugins → commands → LLM.

    Thread-safe: a single ``RLock`` serializes ``process`` for concurrent
    voice + UI workers.
    """

    def __init__(
        self,
        *,
        memory: MemorySystem,
        router: ModelRouter,
        commands: CommandCenter,
        learner: SelfLearner,
        speak: Callable[[str], None],
        emit_emotion: Optional[Callable[[str], None]] = None,
        plugins: Optional[PluginManager] = None,
        event_bus: Optional["EventBus"] = None,
        rate_limiter: Optional[ProcessRateLimiter] = None,
    ) -> None:
        self._memory = memory
        self._router = router
        self._commands = commands
        self._learner = learner
        self._speak = speak
        self._emit_emotion = emit_emotion
        self._plugins = plugins
        self._event_bus = event_bus
        self._rate_limiter = rate_limiter if rate_limiter is not None else ProcessRateLimiter.from_env()
        self._lock = threading.RLock()

    @property
    def memory(self) -> MemorySystem:
        return self._memory

    @property
    def commands(self) -> CommandCenter:
        return self._commands

    @property
    def learner(self) -> SelfLearner:
        return self._learner

    @property
    def router(self) -> ModelRouter:
        return self._router

    @property
    def event_bus(self) -> Optional["EventBus"]:
        return self._event_bus

    def _speak_safe(self, msg: str) -> None:
        cleaned = (msg or "").strip()
        if not cleaned:
            return
        self._speak(cleaned)

    def _speak_channel(self) -> Callable[[str], None]:
        return self._speak_safe

    def _notify_emotion(self, emotion: str) -> None:
        if self._emit_emotion:
            try:
                self._emit_emotion(emotion)
            except Exception as exc:  # noqa: BLE001
                logger.debug("emit_emotion callback failed: %s", exc, exc_info=True)
        if self._event_bus:
            self._event_bus.publish(EmotionChanged(new_emotion=emotion))

    def _publish_outcome(self, resp: OrchestrationResponse) -> None:
        if not self._event_bus:
            return
        self._event_bus.publish(
            AssistantResponseGenerated(
                response_text=resp.reply,
                emotion=resp.emotion,
                source=resp.source,
                handled_by_command=resp.handled_by_command,
                router_provider=resp.router_provider,
                router_metadata=resp.router_metadata,
            )
        )
        if resp.source == "llm_error":
            self._event_bus.publish(
                CommandExecuted(command_name="llm_router", status="failure")
            )
        elif resp.source == "llm":
            self._event_bus.publish(
                CommandExecuted(command_name="llm_router", status="success")
            )
        elif resp.handled_by_command or resp.source.startswith("plugin:"):
            self._event_bus.publish(
                CommandExecuted(command_name=resp.source, status="success")
            )

    def process(self, request: OrchestrationRequest) -> OrchestrationResponse:
        stripped = request.text.strip()
        if not stripped:
            return OrchestrationResponse(
                reply="",
                emotion="neutral",
                source="empty",
                handled_by_command=False,
            )

        with self._lock:
            if not self._rate_limiter.allow():
                resp = OrchestrationResponse(
                    reply="Slow down a moment - you're sending messages a bit too fast.",
                    emotion=girlfriend_emotions.EMOTION_LISTENING,
                    source="rate_limited",
                    handled_by_command=False,
                )
                self._speak_safe(resp.reply)
                self._publish_outcome(resp)
                return resp
            return self._process_core(stripped)

    def _process_core(self, stripped: str) -> OrchestrationResponse:
        if self._event_bus:
            self._event_bus.publish(MessageReceived(sender="user", content=stripped))

        feedback_reply = self._learner.maybe_handle_feedback_utterance(stripped)
        if feedback_reply is not None:
            emotion = girlfriend_emotions.EMOTION_HAPPY
            if "sorry" in feedback_reply.lower():
                emotion = girlfriend_emotions.EMOTION_LISTENING
            self._notify_emotion(emotion)
            self._memory.add_conversation(stripped, feedback_reply, emotion)
            self._learner.record_exchange(stripped, feedback_reply)
            self._speak_safe(feedback_reply)
            resp = OrchestrationResponse(
                reply=feedback_reply,
                emotion=emotion,
                source="feedback",
                handled_by_command=True,
            )
            self._publish_outcome(resp)
            return resp

        if self._plugins is not None:
            ctx = PluginContext(self._memory, self._speak_channel())
            plugin_hit = self._plugins.process_message(ctx, stripped)
            if plugin_hit is not None:
                reply, emotion, module = plugin_hit
                self._notify_emotion(emotion)
                self._memory.add_conversation(stripped, reply, emotion)
                self._learner.record_exchange(stripped, reply)
                self._speak_safe(reply)
                resp = OrchestrationResponse(
                    reply=reply,
                    emotion=emotion,
                    source=f"plugin:{module}",
                    handled_by_command=True,
                )
                self._publish_outcome(resp)
                return resp

        speak_fn = self._speak_channel()
        cmd: CommandResult = self._commands.dispatch(stripped, speak_fn)
        if cmd.handled:
            self._notify_emotion(cmd.emotion)
            reply_text = cmd.reply.strip() or "Done."
            self._memory.add_conversation(stripped, reply_text, cmd.emotion)
            self._learner.record_exchange(stripped, reply_text)
            self._speak_safe(reply_text)
            resp = OrchestrationResponse(
                reply=reply_text,
                emotion=cmd.emotion,
                source=cmd.source,
                handled_by_command=True,
            )
            self._publish_outcome(resp)
            return resp

        tone_hint = self._learner.tone_hint_for_prompt()
        system_prompt = SUPER_GIRLFRIEND_SYSTEM_PROMPT.strip()
        user_name = self._commands.build_context(speak_fn).profile_name
        system_prompt += f"\n- The user's preferred name is {user_name}."
        if tone_hint:
            system_prompt += f"\n- Tone hint: {tone_hint}"

        recent = self._memory.recent_conversations(limit=10)
        context_lines = []
        for turn in recent:
            context_lines.append(f"User: {turn['user_message']}")
            context_lines.append(f"You: {turn['ai_response']}")
        context_block = "\n".join(context_lines)
        enriched_prompt = stripped
        if context_block:
            enriched_prompt = f"Recent conversation:\n{context_block}\n\nUser: {stripped}"

        emotion = girlfriend_emotions.classify_user_message(stripped)
        self._notify_emotion(emotion)

        try:
            routed: RouterResult = self._router.generate(
                enriched_prompt,
                system=system_prompt,
                temperature=0.72 if emotion == girlfriend_emotions.EMOTION_LOVING else 0.7,
                max_tokens=900,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Model routing failed: %s", exc)
            fallback = (
                "I hit a snag talking to the cloud models. "
                "Double-check your API keys or start Ollama, then try again."
            )
            self._memory.add_conversation(stripped, fallback, girlfriend_emotions.EMOTION_SAD)
            self._learner.record_exchange(stripped, fallback)
            self._speak_safe(fallback)
            resp = OrchestrationResponse(
                reply=fallback,
                emotion=girlfriend_emotions.EMOTION_SAD,
                source="llm_error",
                handled_by_command=False,
            )
            self._publish_outcome(resp)
            return resp

        reply = (routed.text or "").strip()
        if not reply:
            reply = "I did not get any text back from the model. Try again or check your API keys."
        logger.info(
            "LLM response via provider=%s emotion=%s chars=%d",
            routed.provider,
            emotion,
            len(reply),
        )
        self._memory.add_conversation(stripped, reply, emotion)
        self._learner.record_exchange(stripped, reply)
        self._speak_safe(reply)
        resp = OrchestrationResponse(
            reply=reply,
            emotion=emotion,
            source="llm",
            handled_by_command=False,
            router_provider=routed.provider,
            router_metadata=routed.metadata,
        )
        self._publish_outcome(resp)
        return resp
