"""
Deterministic multi-provider fallback chain with structured diagnostics.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence

from girlfriend.ai_models.local_offline_responder import offline_reply, summarize_provider_failures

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
        user_name: str = "Shamim",
        memory_facts: Optional[Sequence[str]] = None,
    ) -> tuple[str, tuple[FallbackAttempt, ...]]:
        attempts: list[FallbackAttempt] = []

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
                detail = str(exc)
                logger.warning("%s provider failed: %s", label, exc)
                attempts.append(FallbackAttempt(label, False, detail))

        reply = offline_reply(
            prompt,
            user_name=user_name,
            memory_facts=memory_facts,
            attempts=attempts,
        )
        attempts.append(
            FallbackAttempt(
                "offline_responder",
                True,
                summarize_provider_failures(attempts),
            )
        )
        return reply, tuple(attempts)
