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

from girlfriend.ai_models.model_router import AURA_SYSTEM_PROMPT, ModelRouter, RouterResult
from girlfriend.ai_models.persona import build_persona_prompt, ensure_girlfriend_profile
from girlfriend.core.conversation_learner import learn_from_exchange
from girlfriend.core.conversation_summarizer import maybe_schedule_summarization
from girlfriend.commands import girlfriend_emotions
from girlfriend.core.command_center import CommandCenter, CommandResult
from girlfriend.core.memory_system import MemorySystem
from girlfriend.core.security import ProcessRateLimiter
from girlfriend.core.vector_memory import VectorMemory, format_recall_hits
from girlfriend.core.self_learner import SelfLearner
from girlfriend.domain.pipeline import PipelineStage
from girlfriend.plugins.plugin_manager import PluginContext, PluginManager

if TYPE_CHECKING:
    from girlfriend.services.control_registry import ControlRegistry
    from girlfriend.services.event_bus import EventBus
    from girlfriend.services.module_registry import ModuleRegistry

from girlfriend.services.events import (
    AssistantResponseGenerated,
    CommandExecuted,
    EmotionChanged,
    MessageReceived,
    PipelineTraceRecorded,
)
from girlfriend.services.telemetry_store import TelemetryStore

logger = logging.getLogger(__name__)

_CONTEXT_TURNS = 6
_CONTEXT_LINE_MAX = 180
_LLM_MAX_TOKENS = 512


def _clip_line(text: str, limit: int = _CONTEXT_LINE_MAX) -> str:
    clean = (text or "").strip().replace("\n", " ")
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1] + "…"


def _build_memory_context(
    memory: MemorySystem,
    current_user: str,
    vector: VectorMemory | None = None,
) -> tuple[str, str, list[str]]:
    """Return (system_facts_block, enriched_user_prompt_suffix, fact_lines for router)."""
    facts = memory.list_facts(limit=12)
    fact_lines = [f"{f['key']}: {f['value']}" for f in facts if f.get("value")]
    display_lines = [f"- {line}" for line in fact_lines]
    facts_block = ""
    if display_lines:
        facts_block = "Known facts about Shamim:\n" + "\n".join(display_lines)

    prof = memory.get_primary_profile()
    if prof:
        extras: list[str] = []
        if prof.relationship_status:
            extras.append(f"relationship: {prof.relationship_status}")
        if prof.favorite_color:
            extras.append(f"favorite color: {prof.favorite_color}")
        if extras:
            facts_block += ("\n\n" if facts_block else "") + "Profile:\n" + "\n".join(
                f"- {line}" for line in extras
            )

    recent = memory.recent_conversations(limit=_CONTEXT_TURNS)
    context_lines: list[str] = []
    for turn in recent:
        user_msg = _clip_line(turn.get("user_message") or "")
        ai_msg = _clip_line(turn.get("ai_response") or "")
        if user_msg and user_msg != current_user:
            context_lines.append(f"User: {user_msg}")
        if ai_msg:
            context_lines.append(f"You: {ai_msg}")

    if vector and vector.enabled:
        existing_keys = {f["key"] for f in facts if f.get("key")}
        hits = vector.search(current_user, limit=5)
        recall_block = format_recall_hits(hits, existing_fact_keys=existing_keys)
        if recall_block:
            facts_block += ("\n\n" if facts_block else "") + recall_block
            for hit in hits:
                if hit.source == "fact" and hit.text not in fact_lines:
                    fact_lines.append(hit.text)

    context_block = "\n".join(context_lines)
    enriched = current_user
    if context_block:
        enriched = f"Recent conversation:\n{context_block}\n\nUser: {current_user}"
    return facts_block, enriched, fact_lines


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
        vector: Optional[VectorMemory] = None,
    ) -> None:
        self._memory = memory
        self._vector = vector
        self._router = router
        self._commands = commands
        self._learner = learner
        self._speak = speak
        self._emit_emotion = emit_emotion
        self._plugins = plugins
        self._event_bus = event_bus
        self._rate_limiter = rate_limiter if rate_limiter is not None else ProcessRateLimiter.from_env()
        self._lock = threading.RLock()
        self._control: Optional["ControlRegistry"] = None
        self._module_registry: Optional["ModuleRegistry"] = None

    def attach_control_registry(self, control: "ControlRegistry") -> None:
        self._control = control

    def attach_module_registry(self, registry: "ModuleRegistry") -> None:
        self._module_registry = registry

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

    def _persist_turn(
        self,
        user_message: str,
        ai_response: str,
        emotion: Optional[str] = None,
    ) -> None:
        conv_id = self._memory.add_conversation(user_message, ai_response, emotion)
        if self._vector and self._vector.enabled:
            self._vector.index_turn(
                user_message,
                ai_response,
                conv_id=conv_id,
                emotion=emotion,
            )
        maybe_schedule_summarization(
            self._memory,
            router=self._router,
            vector=self._vector,
        )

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

    def _set_stage(self, stage: str) -> None:
        if self._control is not None:
            self._control.set_pipeline_stage(stage)

    def _publish_trace(self, stages: tuple[PipelineStage, ...], turn_id: str) -> None:
        if self._event_bus:
            self._event_bus.publish(PipelineTraceRecorded(stages=stages, turn_id=turn_id))

    def _finish_turn(
        self,
        resp: OrchestrationResponse,
        stages: list[PipelineStage],
        turn_id: str,
    ) -> OrchestrationResponse:
        """Publish trace first, then outcome so UI thoughts keep the final reply."""
        self._set_stage("idle")
        self._publish_trace(tuple(stages), turn_id)
        self._publish_outcome(resp)
        return resp

    def _process_core(self, stripped: str) -> OrchestrationResponse:
        turn_id = TelemetryStore.new_turn_id()
        stages: list[PipelineStage] = []
        self._set_stage("message_received")

        if self._event_bus:
            self._event_bus.publish(MessageReceived(sender="user", content=stripped))

        self._set_stage("self_learner")
        feedback_reply = self._learner.maybe_handle_feedback_utterance(stripped)
        if feedback_reply is not None:
            emotion = girlfriend_emotions.EMOTION_HAPPY
            if "sorry" in feedback_reply.lower():
                emotion = girlfriend_emotions.EMOTION_LISTENING
            stages.append(PipelineStage("self_learner", "success", "feedback"))
            self._notify_emotion(emotion)
            self._persist_turn(stripped, feedback_reply, emotion)
            learn_from_exchange(
                self._memory, stripped, feedback_reply, emotion=emotion, vector=self._vector
            )
            self._learner.record_exchange(stripped, feedback_reply)
            self._speak_safe(feedback_reply)
            resp = OrchestrationResponse(
                reply=feedback_reply,
                emotion=emotion,
                source="feedback",
                handled_by_command=True,
            )
            return self._finish_turn(resp, stages, turn_id)
        stages.append(PipelineStage("self_learner", "skip", ""))

        if self._plugins is not None:
            self._set_stage("plugins")
            ctx = PluginContext(self._memory, self._speak_channel())
            plugin_hit = self._plugins.process_message(ctx, stripped)
            if plugin_hit is not None:
                reply, emotion, module = plugin_hit
                stages.append(PipelineStage("plugin", "success", module))
                self._notify_emotion(emotion)
                self._persist_turn(stripped, reply, emotion)
                learn_from_exchange(
                    self._memory, stripped, reply, emotion=emotion, vector=self._vector
                )
                self._learner.record_exchange(stripped, reply)
                self._speak_safe(reply)
                resp = OrchestrationResponse(
                    reply=reply,
                    emotion=emotion,
                    source=f"plugin:{module}",
                    handled_by_command=True,
                )
                return self._finish_turn(resp, stages, turn_id)
        stages.append(PipelineStage("plugins", "skip", ""))

        speak_fn = self._speak_channel()
        self._set_stage("commands")
        cmd: CommandResult = self._commands.dispatch(stripped, speak_fn)
        if cmd.handled:
            stages.append(PipelineStage("command", "success", cmd.source))
            self._notify_emotion(cmd.emotion)
            reply_text = cmd.reply.strip() or "Done."
            self._persist_turn(stripped, reply_text, cmd.emotion)
            learn_from_exchange(
                self._memory, stripped, reply_text, emotion=cmd.emotion, vector=self._vector
            )
            self._learner.record_exchange(stripped, reply_text)
            self._speak_safe(reply_text)
            resp = OrchestrationResponse(
                reply=reply_text,
                emotion=cmd.emotion,
                source=cmd.source,
                handled_by_command=True,
            )
            return self._finish_turn(resp, stages, turn_id)
        stages.append(PipelineStage("commands", "skip", ""))

        if self._control is not None and not self._control.llm_allowed():
            stages.append(PipelineStage("llm", "blocked", "manual_mode"))
            reply = "Manual mode is active. LLM autopilot is disabled."
            self._notify_emotion(girlfriend_emotions.EMOTION_LISTENING)
            resp = OrchestrationResponse(
                reply=reply,
                emotion=girlfriend_emotions.EMOTION_LISTENING,
                source="manual_mode",
                handled_by_command=False,
            )
            return self._finish_turn(resp, stages, turn_id)

        tone_hint = self._learner.tone_hint_for_prompt()
        system_prompt = AURA_SYSTEM_PROMPT.strip()
        user_name = self._commands.build_context(speak_fn).profile_name
        ensure_girlfriend_profile(self._memory, user_name)
        system_prompt += f"\n- The user's preferred name is {user_name}."
        system_prompt += "\n" + build_persona_prompt(self._memory, user_name)
        if tone_hint:
            system_prompt += f"\n- Tone hint: {tone_hint}"

        facts_block, enriched_prompt, fact_lines = _build_memory_context(
            self._memory, stripped, self._vector
        )
        if facts_block:
            system_prompt += f"\n\n{facts_block}"

        emotion = girlfriend_emotions.classify_user_message(stripped)
        self._notify_emotion(emotion)

        self._set_stage("llm")
        import time as _time

        t0 = _time.perf_counter()
        try:
            routed: RouterResult = self._router.generate(
                enriched_prompt,
                system=system_prompt,
                temperature=0.72 if emotion == girlfriend_emotions.EMOTION_LOVING else 0.7,
                max_tokens=_LLM_MAX_TOKENS,
                memory_facts=fact_lines,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Model routing failed: %s", exc)
            stages.append(PipelineStage("llm", "failure", str(exc)))
            from girlfriend.ai_models.local_offline_responder import offline_reply

            fallback = offline_reply(stripped, user_name=user_name, memory_facts=fact_lines)
            self._persist_turn(stripped, fallback, girlfriend_emotions.EMOTION_SAD)
            learn_from_exchange(
                self._memory,
                stripped,
                fallback,
                emotion=girlfriend_emotions.EMOTION_SAD,
                vector=self._vector,
            )
            self._learner.record_exchange(stripped, fallback)
            self._speak_safe(fallback)
            resp = OrchestrationResponse(
                reply=fallback,
                emotion=girlfriend_emotions.EMOTION_SAD,
                source="offline",
                handled_by_command=False,
                router_provider="offline_responder",
            )
            return self._finish_turn(resp, stages, turn_id)

        latency_ms = (_time.perf_counter() - t0) * 1000.0
        if self._control is not None:
            self._control.set_last_provider(routed.provider)

        reply = (routed.text or "").strip()
        if not reply:
            from girlfriend.ai_models.local_offline_responder import offline_reply

            reply = offline_reply(stripped, user_name=user_name, memory_facts=fact_lines)
        stages.append(PipelineStage("llm", "success", routed.provider))
        logger.info(
            "LLM response via provider=%s emotion=%s chars=%d latency_ms=%.1f",
            routed.provider,
            emotion,
            len(reply),
            latency_ms,
        )
        meta = dict(routed.metadata or {})
        meta["latency_ms"] = round(latency_ms, 2)
        self._persist_turn(stripped, reply, emotion)
        learn_from_exchange(
            self._memory, stripped, reply, emotion=emotion, vector=self._vector
        )
        self._learner.record_exchange(stripped, reply)
        self._speak_safe(reply)
        source = "offline" if routed.provider == "offline_responder" else "llm"
        resp = OrchestrationResponse(
            reply=reply,
            emotion=emotion,
            source=source,
            handled_by_command=False,
            router_provider=routed.provider,
            router_metadata=meta,
        )
        return self._finish_turn(resp, stages, turn_id)
