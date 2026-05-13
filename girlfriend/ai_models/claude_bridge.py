"""
Anthropic Claude bridge with API key validation.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class ClaudeBridge:
    model: str = "claude-3-5-sonnet-20241022"
    api_key: Optional[str] = None

    def __post_init__(self) -> None:
        from girlfriend.core.security import SecurityManager

        self.api_key = (self.api_key or SecurityManager.get_optional_secret("ANTHROPIC_API_KEY") or "").strip()
        env_model = (SecurityManager.get_env("ANTHROPIC_MODEL") or "").strip()
        if env_model:
            self.model = env_model
        else:
            self.model = str(self.model or "claude-3-5-sonnet-20241022").strip()

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def health_check(self) -> dict[str, Any]:
        if not self.is_configured():
            return {"ok": False, "configured": False, "error": "ANTHROPIC_API_KEY is not set."}
        try:
            from anthropic import Anthropic  # type: ignore import-not-found

            client = Anthropic(api_key=self.api_key)
            msg = client.messages.create(
                model=self.model,
                max_tokens=8,
                temperature=0.0,
                messages=[{"role": "user", "content": "Reply with pong only."}],
            )
            text = self._extract_text(msg)
            return {"ok": bool(text), "configured": True, "probe": text[:32]}
        except Exception as exc:  # noqa: BLE001
            logger.info("Claude health check failed: %s", exc)
            return {"ok": False, "configured": True, "error": str(exc)}

    def generate(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        temperature: float = 0.75,
        max_tokens: int = 1024,
    ) -> str:
        if not self.is_configured():
            raise RuntimeError("ANTHROPIC_API_KEY is not configured.")

        try:
            from anthropic import Anthropic  # type: ignore import-not-found
        except ImportError as exc:
            raise RuntimeError("anthropic package is not installed.") from exc

        client = Anthropic(api_key=self.api_key)
        sys_prompt = (system or "").strip()
        try:
            message = client.messages.create(
                model=self.model,
                max_tokens=int(max_tokens),
                temperature=float(temperature),
                messages=[{"role": "user", "content": prompt}],
                **({"system": sys_prompt} if sys_prompt else {}),
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Claude generation failed: {exc}") from exc

        text = self._extract_text(message)
        if not text.strip():
            raise RuntimeError("Claude returned an empty response.")
        return text.strip()

    @staticmethod
    def _extract_text(message: Any) -> str:
        parts = getattr(message, "content", []) or []
        chunks: list[str] = []
        for block in parts:
            text = getattr(block, "text", None)
            if isinstance(text, str):
                chunks.append(text)
        return "".join(chunks)
