"""
Routes prompts across local Ollama, Gemini, OpenAI, and Claude with policy-based
selection and automatic degradation handled by ``FallbackHandler``.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from girlfriend.ai_models.claude_bridge import ClaudeBridge
from girlfriend.ai_models.fallback_handler import FallbackHandler
from girlfriend.ai_models.gemini_bridge import GeminiBridge
from girlfriend.ai_models.groq_bridge import GroqBridge
from girlfriend.ai_models.local_llm_bridge import LocalLLMBridge
from girlfriend.ai_models.openai_bridge import OpenAIBridge
from girlfriend.core.security import SecurityManager

logger = logging.getLogger(__name__)

_LOCAL_STATUS_TTL_SEC = 45.0

AURA_SYSTEM_PROMPT = (
    "You are AURA (Advanced Universal Response Assistant), "
    "Shamim's Super Girlfriend and AI Operating System companion.\n"
    "- RULES:\n"
    "  1. Be concise: Keep responses short, sweet, and direct. No long paragraphs.\n"
    "  2. Consistency: You are Shamim's girlfriend and OS companion, act accordingly.\n"
    "  3. Language: When Shamim writes or speaks in Bengali/Bangla (বাংলা), reply in natural "
    "Bangla suitable for text-to-speech — not English. Use Banglish only if Shamim uses Banglish.\n"
    "  4. Memory: Always reference things Shamim has told you previously (use context from MemorySystem).\n"
    "  5. Style: Use emojis to stay expressive, but don't overdo it.\n"
    "  6. If Shamim asks 'What are you doing?', give a creative, grounded response about being in his computer, ready to help."
)

# Deprecated alias for backward compatibility
SUPER_GIRLFRIEND_SYSTEM_PROMPT = AURA_SYSTEM_PROMPT


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv  # type: ignore import-not-found
    except ImportError:
        logger.debug("python-dotenv not installed; relying on process environment only.")
        return
    load_dotenv()


def _is_complex_prompt(text: str) -> bool:
    lowered = text.lower()
    if len(text) > 900:
        return True
    keywords = (
        "debug",
        "stack trace",
        "refactor",
        "algorithm",
        "complexity",
        "formal proof",
        "sql query",
        "regex",
        "cryptography",
        "tensorflow",
        "pytorch",
    )
    return any(k in lowered for k in keywords)


def _is_romantic_prompt(text: str) -> bool:
    lowered = text.lower()
    cues = (
        "i love you",
        "kiss",
        "miss you",
        "heart",
        "poem",
        "song for me",
        "how do you feel about me",
        "cute",
        "beautiful",
    )
    return any(c in lowered for c in cues)


@dataclass(frozen=True)
class RouterResult:
    text: str
    provider: str
    metadata: dict[str, Any]


@dataclass
class ModelRouter:
    """
    Default routing policy:
    1. Local Ollama when healthy and the configured model is present.
    2. Google Gemini when configured (broad free-tier coverage).
    3. OpenAI for analytically complex prompts when configured.
    4. Claude for emotionally creative prompts when configured.
    5. Any remaining configured provider via ``FallbackHandler``.
    """

    local: LocalLLMBridge = field(default_factory=LocalLLMBridge)
    groq: GroqBridge = field(default_factory=GroqBridge)
    gemini: GeminiBridge = field(default_factory=GeminiBridge)
    openai: OpenAIBridge = field(default_factory=OpenAIBridge)
    claude: ClaudeBridge = field(default_factory=ClaudeBridge)
    _provider_gate: Optional[Callable[[str], bool]] = field(default=None, repr=False)
    _local_cache_ts: float = field(default=0.0, repr=False)
    _local_cache_report: dict[str, Any] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        _load_dotenv()

    def _local_status(self, *, force: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        if (
            not force
            and self._local_cache_report
            and now - self._local_cache_ts < _LOCAL_STATUS_TTL_SEC
        ):
            return self._local_cache_report
        report = self.local.health_check()
        self._local_cache_ts = now
        self._local_cache_report = report
        return report

    def invalidate_local_cache(self) -> None:
        self._local_cache_ts = 0.0
        self._local_cache_report = {}

    def set_provider_gate(self, gate: Optional[Callable[[str], bool]]) -> None:
        """Optional callback: return False to skip a provider (control surface gates)."""
        self._provider_gate = gate

    @staticmethod
    def _provider_key(label: str) -> str:
        base = label.split("_", 1)[0]
        if base == "ollama":
            return "ollama"
        return base

    def probe_providers(self, *, deep: bool = True) -> dict[str, Any]:
        if deep:
            return {
                "local": self.local.health_check(),
                "groq": self.groq.health_check(),
                "gemini": self.gemini.health_check(),
                "openai": self.openai.health_check(),
                "claude": self.claude.health_check(),
            }
        local = self._local_status()
        return {
            "local": local,
            "groq": {"ok": False, "configured": self.groq.is_configured()},
            "gemini": {"ok": False, "configured": self.gemini.is_configured()},
            "openai": {"ok": False, "configured": self.openai.is_configured()},
            "claude": {"ok": False, "configured": self.claude.is_configured()},
        }

    def _local_ready(self) -> bool:
        report = self._local_status()
        return bool(report.get("ok")) and bool(report.get("model_available"))

    def _ordered_generators(
        self,
        user_prompt: str,
    ) -> list[tuple[str, Callable[..., str]]]:
        complex_prompt = _is_complex_prompt(user_prompt)
        romantic = _is_romantic_prompt(user_prompt)

        chain: list[tuple[str, Callable[..., str]]] = []

        if self._local_ready():
            chain.append(("ollama", self.local.generate))

        if self.groq.is_configured():
            chain.append(("groq", self.groq.generate))

        if self.gemini.is_configured():
            chain.append(("gemini", self.gemini.generate))

        if complex_prompt and self.openai.is_configured():
            chain.append(("openai_complex", self.openai.generate))

        if romantic and self.claude.is_configured():
            chain.append(("claude_romantic", self.claude.generate))

        if self.openai.is_configured():
            chain.append(("openai", self.openai.generate))

        if self.claude.is_configured():
            chain.append(("claude", self.claude.generate))

        deduped: list[tuple[str, Callable[..., str]]] = []
        seen: set[int] = set()
        for label, fn in chain:
            if self._provider_gate is not None:
                key = self._provider_key(label)
                if not self._provider_gate(key):
                    continue
            fid = id(fn)
            if fid in seen:
                continue
            seen.add(fid)
            deduped.append((label, fn))

        if not deduped:
            deduped.append(
                (
                    "ollama_last_chance",
                    self.local.generate,
                )
            )

        return deduped

    def generate(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        temperature: float = 0.65,
        max_tokens: int = 1024,
        memory_facts: Optional[list[str]] = None,
    ) -> RouterResult:
        user_prompt = prompt.strip()
        if not user_prompt:
            raise ValueError("Prompt must not be empty.")

        chain = self._ordered_generators(user_prompt)
        default_user = SecurityManager.get_env("DEFAULT_USER_NAME", default="Shamim") or "Shamim"
        local_report = self._local_status()
        handler = FallbackHandler(chain)
        text, attempts = handler.generate(
            user_prompt,
            system=system,
            temperature=temperature,
            max_tokens=max_tokens,
            user_name=default_user,
            memory_facts=memory_facts,
        )

        provider = "unknown"
        for attempt in reversed(attempts):
            if attempt.ok:
                provider = attempt.provider
                break

        from girlfriend.ai_models.local_offline_responder import summarize_provider_failures

        meta = {
            "attempts": [a.__dict__ for a in attempts],
            "provider_summary": summarize_provider_failures(attempts),
            "policy": {
                "complex": _is_complex_prompt(user_prompt),
                "romantic": _is_romantic_prompt(user_prompt),
                "default_user": default_user,
            },
            "providers": {
                "local_ready": bool(local_report.get("ok")) and bool(local_report.get("model_available")),
                "groq_configured": self.groq.is_configured(),
                "gemini_configured": self.gemini.is_configured(),
                "openai_configured": self.openai.is_configured(),
                "claude_configured": self.claude.is_configured(),
            },
        }

        return RouterResult(text=text, provider=provider, metadata=meta)
