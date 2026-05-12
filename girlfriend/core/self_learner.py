"""
Continuous learning hooks, reinforcement signals, and lightweight telemetry.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from girlfriend.core.memory_system import MemorySystem

logger = logging.getLogger(__name__)


@dataclass
class LearningState:
    positive_reinforcements: int = 0
    negative_signals: int = 0
    last_notes: list[str] = field(default_factory=list)


class SelfLearner:
    """
    Tracks conversational reinforcement ("good girl" / "bad girl") and
    stores compact notes inside ``learning_state.json`` beside the database.
    """

    def __init__(
        self,
        memory: MemorySystem,
        state_path: Optional[Path] = None,
    ) -> None:
        self._memory = memory
        self._state_path = state_path or (memory.db_path.parent / "learning_state.json")
        self._lock = threading.RLock()
        self._last_user_command = ""
        self._last_ai_response = ""
        self._state = self._load_state()

    def _load_state(self) -> LearningState:
        if not self._state_path.exists():
            return LearningState()
        try:
            raw = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Could not read learning state: %s", exc)
            return LearningState()
        return LearningState(
            positive_reinforcements=int(raw.get("positive_reinforcements", 0)),
            negative_signals=int(raw.get("negative_signals", 0)),
            last_notes=list(raw.get("last_notes", []))[-50:],
        )

    def _persist(self) -> None:
        payload = {
            "positive_reinforcements": self._state.positive_reinforcements,
            "negative_signals": self._state.negative_signals,
            "last_notes": self._state.last_notes[-50:],
        }
        self._state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def record_exchange(self, user_command: str, ai_response: str) -> None:
        with self._lock:
            self._last_user_command = user_command.strip()
            self._last_ai_response = ai_response.strip()

    def reinforce_positive(self, ai_snippet: str) -> None:
        with self._lock:
            self._state.positive_reinforcements += 1
            note = f"Positive reinforcement for response: {ai_snippet[:160]}"
            self._state.last_notes.append(note)
            self._persist()
        try:
            self._memory.upsert_fact("feedback_tone", "positive", confidence=70)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not upsert feedback tone: %s", exc)

    def adjust_behavior(self, user_command: str) -> None:
        with self._lock:
            self._state.negative_signals += 1
            note = (
                f"Negative signal after user said: {user_command[:160]}. "
                "Will prefer shorter, safer replies until rebalanced."
            )
            self._state.last_notes.append(note)
            self._persist()
        try:
            self._memory.upsert_fact("feedback_tone", "cautious", confidence=65)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not upsert cautious tone: %s", exc)

    def learn_from_feedback(
        self,
        user_command: str,
        ai_response: str,
        user_reaction: str,
    ) -> str:
        low = user_reaction.lower()
        if re.search(r"\bgood girl\b", low):
            self.reinforce_positive(ai_response)
            return "Thank you! I will keep steering toward answers like that."
        if re.search(r"\bbad girl\b", low):
            self.adjust_behavior(user_command)
            return "I'm sorry—I'll soften my approach. Tell me what you need differently."
        if re.search(r"\bthumbs up\b", low) or "👍" in user_reaction:
            self.reinforce_positive(ai_response)
            return "Noted as a thumbs-up. I love that energy."
        if re.search(r"\bthumbs down\b", low) or "👎" in user_reaction:
            self.adjust_behavior(user_command)
            return "Understood. I'll rethink that style of answer."
        with self._lock:
            self._state.last_notes.append(
                f"Neutral feedback on `{user_command[:120]}` / `{user_reaction[:120]}`."
            )
            self._persist()
        return "Feedback logged. I'll keep tuning quietly in the background."

    def maybe_handle_feedback_utterance(self, text: str) -> Optional[str]:
        """
        If the utterance is a standalone reinforcement phrase referencing the
        most recent exchange, return a spoken reply. Otherwise return None.
        """
        stripped = text.strip()
        if not stripped:
            return None
        low = stripped.lower()
        if not (
            re.search(r"\bgood girl\b", low)
            or re.search(r"\bbad girl\b", low)
            or re.search(r"\bthumbs up\b", low)
            or re.search(r"\bthumbs down\b", low)
            or "👍" in stripped
            or "👎" in stripped
        ):
            return None

        with self._lock:
            last_ai = self._last_ai_response
            last_user = self._last_user_command

        if not last_ai:
            return self.learn_from_feedback("(unknown prior command)", "", stripped)

        return self.learn_from_feedback(last_user, last_ai, stripped)

    def tone_hint_for_prompt(self) -> str:
        """Short system hint consumed by the orchestrator."""
        tone = self._memory.get_fact("feedback_tone")
        if tone == "cautious":
            return "User recently preferred shorter, gentler answers."
        if tone == "positive":
            return "User recently reacted positively—match that warmth."
        return ""
