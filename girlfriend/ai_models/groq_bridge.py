"""
Groq OpenAI-compatible API bridge (fast free-tier LLM).
Get a key: https://console.groq.com/keys
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Optional

logger = logging.getLogger(__name__)

_GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


@dataclass
class GroqBridge:
    model: str = "llama-3.3-70b-versatile"
    api_key: Optional[str] = None

    def __post_init__(self) -> None:
        from girlfriend.core.security import SecurityManager

        self.api_key = (self.api_key or SecurityManager.get_optional_secret("GROQ_API_KEY") or "").strip()
        env_model = (SecurityManager.get_env("GROQ_MODEL") or "").strip()
        if env_model:
            self.model = env_model

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def health_check(self) -> dict[str, Any]:
        if not self.is_configured():
            return {"ok": False, "configured": False, "error": "GROQ_API_KEY is not set."}
        try:
            text = self.generate("Reply with the single word: pong", max_tokens=8, temperature=0.0)
            return {"ok": bool(text), "configured": True, "probe_response": text[:32]}
        except Exception as exc:  # noqa: BLE001
            logger.info("Groq health check failed: %s", exc)
            return {"ok": False, "configured": True, "error": str(exc)}

    def generate(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> str:
        if not self.is_configured():
            raise RuntimeError("GROQ_API_KEY is not configured.")

        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        try:
            import httpx
        except ImportError as exc:
            raise RuntimeError("httpx is required for Groq bridge.") from exc

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": float(temperature),
            "max_tokens": int(max_tokens),
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=60.0) as client:
                resp = client.post(_GROQ_CHAT_URL, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:400] if exc.response is not None else str(exc)
            raise RuntimeError(f"Groq HTTP error: {exc.response.status_code} {detail}") from exc
        except httpx.RequestError as exc:
            raise RuntimeError(f"Groq request failed: {exc}") from exc

        choices = data.get("choices") if isinstance(data, dict) else None
        if isinstance(choices, list) and choices:
            message = choices[0].get("message") if isinstance(choices[0], dict) else None
            if isinstance(message, dict):
                content = message.get("content")
                if isinstance(content, str) and content.strip():
                    return content.strip()
        raise RuntimeError("Groq returned an empty response.")
