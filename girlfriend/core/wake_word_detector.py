"""
Wake phrase detection for Super Girlfriend.
Uses configurable phrases and case-insensitive prefix matching on raw text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Sequence


@dataclass
class WakeWordDetector:
    """
    Detects whether an utterance starts with a configured wake phrase and
    strips it to yield the user command payload.
    """

    phrases: Sequence[str] = field(
        default_factory=lambda: (
            "hey super girlfriend",
            "super girlfriend",
            "hey girlfriend",
            "girlfriend",
        )
    )
    _compiled: tuple[re.Pattern[str], ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        raw_list = [str(p).strip() for p in self.phrases if str(p).strip()]
        self.phrases = tuple(sorted(set(raw_list), key=len, reverse=True))
        compiled: list[re.Pattern[str]] = []
        for phrase in self.phrases:
            escaped = re.escape(phrase)
            pattern = re.compile(
                rf"^\s*{escaped}\b[\s,;:!]*",
                flags=re.IGNORECASE,
            )
            compiled.append(pattern)
        self._compiled = tuple(compiled)

    def set_phrases(self, phrases: Iterable[str]) -> None:
        self.phrases = tuple(str(p) for p in phrases if str(p).strip())
        self.__post_init__()

    def _token_words(self, transcript: str) -> list[str]:
        return re.findall(r"\S+", transcript.strip())

    def _starts_with_phrase_words(self, words: list[str], phrase: str) -> bool:
        phrase_words = phrase.split()
        if not phrase_words or len(words) < len(phrase_words):
            return False
        return all(
            words[i].lower() == phrase_words[i].lower()
            for i in range(len(phrase_words))
        )

    def is_wake(self, transcript: str) -> bool:
        raw = transcript.strip()
        if not raw:
            return False
        for pat in self._compiled:
            if pat.match(raw):
                return True
        words_only = self._token_words(raw)
        for phrase in self.phrases:
            if self._starts_with_phrase_words(words_only, phrase):
                return True
        return False

    def strip_wake_phrase(self, transcript: str) -> str:
        raw = transcript.strip()
        if not raw:
            return ""
        for pat in self._compiled:
            m = pat.match(raw)
            if m:
                return raw[m.end() :].strip()
        words_only = self._token_words(raw)
        if not words_only:
            return ""
        for phrase in self.phrases:
            phrase_words = phrase.split()
            if not phrase_words:
                continue
            if len(words_only) < len(phrase_words):
                continue
            match = all(
                words_only[i].lower() == phrase_words[i].lower()
                for i in range(len(phrase_words))
            )
            if not match:
                continue
            tail_words = words_only[len(phrase_words) :]
            return " ".join(tail_words).strip()
        return raw

    def extract_command(self, transcript: str) -> tuple[bool, str]:
        """
        Returns (wake_detected, command_text).
        If no wake phrase matched, returns (False, original stripped transcript).
        """
        raw = transcript.strip()
        if self.is_wake(raw):
            cmd = self.strip_wake_phrase(raw)
            return True, cmd
        return False, raw
