"""
Auto-summarize long conversation history into durable user_facts.

When conversation count hits the threshold, oldest turns are summarized (LLM
with regex fallback), facts are upserted, and the short-term buffer is trimmed.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from girlfriend.ai_models.model_router import ModelRouter
    from girlfriend.core.memory_system import MemorySystem
    from girlfriend.core.vector_memory import VectorMemory

logger = logging.getLogger(__name__)

_SUMMARIZE_LOCK = threading.Lock()
_SUMMARIZE_RUNNING = False

_SUMMARY_PROMPT = """\
Summarize the following conversation history into durable facts about the user (Shamim).
Output ONLY a JSON array of objects with keys: key, value, confidence (0-100).
Cover preferences, nicknames, emotional milestones, plans, and important events.
Use snake_case keys. Max 25 facts.

Conversation:
{transcript}
"""

_JSON_FACTS = re.compile(r"\[[\s\S]*\]")


def _format_transcript(turns: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for turn in turns:
        user = (turn.get("user_message") or turn.get("user") or "").strip()
        ai = (turn.get("ai_response") or turn.get("assistant") or "").strip()
        if user:
            lines.append(f"User: {user}")
        if ai:
            lines.append(f"AURA: {ai}")
    return "\n".join(lines)


def _parse_facts_json(raw: str) -> list[dict[str, Any]]:
    match = _JSON_FACTS.search(raw)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    out: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key", "")).strip()
        value = str(item.get("value", "")).strip()
        if key and value:
            out.append(
                {
                    "key": key,
                    "value": value,
                    "confidence": int(item.get("confidence", 85)),
                }
            )
    return out


def _regex_fallback_facts(turns: list[dict[str, Any]], memory: "MemorySystem") -> list[dict[str, Any]]:
    from girlfriend.core.conversation_learner import learn_from_exchange

    before = {f["key"] for f in memory.list_facts(limit=500)}
    for turn in turns:
        user = turn.get("user_message") or turn.get("user") or ""
        ai = turn.get("ai_response") or turn.get("assistant") or ""
        learn_from_exchange(memory, user, ai, emotion=turn.get("emotion"))
    after = memory.list_facts(limit=500)
    return [f for f in after if f.get("key") not in before]


def _llm_extract_facts(
    turns: list[dict[str, Any]],
    router: "ModelRouter",
) -> list[dict[str, Any]]:
    transcript = _format_transcript(turns)
    if not transcript.strip():
        return []
    prompt = _SUMMARY_PROMPT.format(transcript=transcript[:12000])
    try:
        result = router.generate(
            prompt,
            system="You extract structured memory facts. Reply with JSON only.",
            temperature=0.2,
            max_tokens=1024,
        )
        return _parse_facts_json(result.text)
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM summarization failed: %s", exc)
        return []


def run_summarization(
    memory: "MemorySystem",
    *,
    router: Optional["ModelRouter"] = None,
    vector: Optional["VectorMemory"] = None,
    threshold: int = 1000,
    keep: int = 200,
    batch_size: int = 800,
) -> dict[str, Any]:
    """Summarize oldest turns when count >= threshold; trim buffer to ``keep``."""
    global _SUMMARIZE_RUNNING  # noqa: PLW0603

    with _SUMMARIZE_LOCK:
        if _SUMMARIZE_RUNNING:
            return {"skipped": True, "reason": "already_running"}
        count = memory.conversation_count()
        if count < threshold:
            return {"skipped": True, "reason": "below_threshold", "count": count}
        _SUMMARIZE_RUNNING = True

    removed_ids: list[int] = []
    facts_written = 0
    try:
        to_summarize = memory.fetch_oldest_conversations(batch_size)
        if not to_summarize:
            return {"skipped": True, "reason": "no_turns"}

        facts: list[dict[str, Any]] = []
        if router is not None:
            facts = _llm_extract_facts(to_summarize, router)
        if not facts:
            facts = _regex_fallback_facts(to_summarize, memory)
        else:
            for fact in facts:
                memory.upsert_fact(
                    str(fact["key"]),
                    str(fact["value"]),
                    confidence=int(fact.get("confidence", 85)),
                )
                if vector is not None and vector.enabled:
                    vector.index_fact(
                        str(fact["key"]),
                        str(fact["value"]),
                        confidence=int(fact.get("confidence", 85)),
                    )
                facts_written += 1

        removed_ids = memory.trim_conversations_keep_recent(keep)
        memory.trim_conversation_json(keep)
        if vector is not None and vector.enabled and removed_ids:
            vector.delete_turns_by_conv_ids(removed_ids)

        logger.info(
            "Conversation summarization complete: facts=%d trimmed=%d kept=%d",
            facts_written,
            len(removed_ids),
            keep,
        )
        return {
            "ok": True,
            "facts_written": facts_written,
            "trimmed": len(removed_ids),
            "kept": keep,
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("Summarization failed: %s", exc)
        return {"ok": False, "error": str(exc)}
    finally:
        with _SUMMARIZE_LOCK:
            _SUMMARIZE_RUNNING = False


def maybe_schedule_summarization(
    memory: "MemorySystem",
    *,
    router: Optional["ModelRouter"] = None,
    vector: Optional["VectorMemory"] = None,
    threshold: int | None = None,
    keep: int | None = None,
) -> None:
    """Fire-and-forget background summarization when threshold is reached."""
    from girlfriend.core.security import SecurityManager

    if threshold is None:
        threshold = int(SecurityManager.get_env("SGF_SUMMARIZE_THRESHOLD", default="1000") or 1000)
    if keep is None:
        keep = int(SecurityManager.get_env("SGF_POST_SUMMARIZE_KEEP", default="200") or 200)

    if memory.conversation_count() < threshold:
        return

    def _job() -> None:
        run_summarization(
            memory,
            router=router,
            vector=vector,
            threshold=threshold,
            keep=keep,
        )

    threading.Thread(target=_job, name="AURA-Summarize", daemon=True).start()
