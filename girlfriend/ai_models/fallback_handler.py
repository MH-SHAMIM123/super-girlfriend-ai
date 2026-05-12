"""
Deterministic multi-provider fallback chain with structured diagnostics.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence

logger = logging.getLogger(__name__)


GeneratorFn = Callable[..., str]


@dataclass(frozen=True)
class FallbackAttempt:
    provider: str
    ok: bool
    detail: str


class FallbackHandler:
    """
    Executes an ordered sequence of callables until one returns non-empty text.
    Each entry is ``(label, fn)`` where ``fn`` matches ``bridge.generate`` kwargs.
    """

    def __init__(self, providers: Sequence[tuple[str, GeneratorFn]]) -> None:
        self._providers: list[tuple[str, GeneratorFn]] = list(providers)

    @property
    def providers(self) -> list[tuple[str, GeneratorFn]]:
        return list(self._providers)

    def generate(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> tuple[str, tuple[FallbackAttempt, ...]]:
        attempts: list[FallbackAttempt] = []
        last_error = ""

        for label, fn in self._providers:
            try:
                text = fn(
                    prompt,
                    system=system,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                if isinstance(text, str) and text.strip():
                    attempts.append(FallbackAttempt(label, True, "success"))
                    return text.strip(), tuple(attempts)
                attempts.append(FallbackAttempt(label, False, "empty_response"))
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                logger.warning("%s provider failed: %s", label, exc)
                attempts.append(FallbackAttempt(label, False, last_error))

        offline = self._offline_message(prompt)
        attempts.append(FallbackAttempt("offline_copy", True, "static_fallback"))
        return offline, tuple(attempts)

    @staticmethod
    def _offline_message(user_prompt: str) -> str:
        preview = (user_prompt or "").strip().replace("\n", " ")
        if len(preview) > 160:
            preview = preview[:157] + "..."
        base = (
            "I'm running in fully offline fallback mode because no cloud or local "
            "model produced a response. Start Ollama or add GEMINI_API_KEY / "
            "OPENAI_API_KEY / ANTHROPIC_API_KEY to your .env file, then try again."
        )
        if preview:
            return f"{base}\n\nI heard you say: {preview}"
        return base
