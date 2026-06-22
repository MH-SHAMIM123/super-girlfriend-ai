"""
Ollama-compatible local LLM bridge (default: http://127.0.0.1:11434).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urljoin

logger = logging.getLogger(__name__)


def _require_httpx():  # noqa: ANN201
    try:
        import httpx
    except ImportError as exc:
        raise RuntimeError(
            "The local Ollama bridge requires httpx. Install dependencies: pip install httpx"
        ) from exc
    return httpx


def _normalize_base(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return "http://127.0.0.1:11434/"
    return u if u.endswith("/") else u + "/"


_AURA_BAKED_MODELS = frozenset({"aura"})


def _memory_only_system(system: str) -> str:
    """Strip baked identity/persona; keep runtime memory blocks for aura model."""
    if not system:
        return ""
    for marker in (
        "\n\nKnown facts",
        "\n\nRelevant memories",
        "\n\nProfile:",
        "\n- Tone hint:",
        "\n- The user's preferred name",
    ):
        if marker in system:
            return system[system.index(marker) :].lstrip()
    return ""


@dataclass
class LocalLLMBridge:
    base_url: str = "http://127.0.0.1:11434"
    model: str = "aura"
    timeout_seconds: float = 120.0

    def uses_baked_system(self) -> bool:
        base = self.model.split(":")[0].lower()
        if base in _AURA_BAKED_MODELS:
            return True
        from girlfriend.core.security import SecurityManager

        flag = (SecurityManager.get_env("AURA_USE_BAKED_SYSTEM") or "").strip().lower()
        return flag in {"1", "true", "yes", "on"}

    def __post_init__(self) -> None:
        from girlfriend.core.security import SecurityManager

        env_base = (SecurityManager.get_env("OLLAMA_BASE_URL") or "").strip()
        if env_base:
            self.base_url = env_base
        env_model = (SecurityManager.get_env("OLLAMA_MODEL") or "").strip()
        if env_model:
            self.model = env_model
        self.base_url = _normalize_base(str(self.base_url))
        self.model = str(self.model or "aura").strip()
        self.timeout_seconds = float(self.timeout_seconds)

    def is_configured(self) -> bool:
        return bool(self.base_url) and bool(self.model)

    def health_check(self) -> dict[str, Any]:
        url = urljoin(self.base_url, "api/tags")
        try:
            httpx = _require_httpx()
            with httpx.Client(timeout=1.5) as client:
                resp = client.get(url)
                resp.raise_for_status()
                data = resp.json()
            models = [m.get("name", "") for m in data.get("models", []) if isinstance(m, dict)]
            reachable = any(
                m == self.model or m.split(":")[0] == self.model.split(":")[0]
                for m in models
            )
            return {
                "ok": True,
                "reachable": True,
                "model_available": reachable,
                "installed_models": models,
            }
        except Exception as exc:  # noqa: BLE001
            logger.info("Ollama health check failed: %s", exc)
            return {"ok": False, "reachable": False, "error": str(exc)}

    def generate(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        temperature: float = 0.65,
        max_tokens: int = 1024,
    ) -> str:
        if not self.is_configured():
            raise RuntimeError("Local LLM bridge is missing base URL or model name.")

        messages: list[dict[str, str]] = []
        effective_system = system
        if system and self.uses_baked_system():
            effective_system = _memory_only_system(system) or None
        if effective_system:
            messages.append({"role": "system", "content": effective_system})
        messages.append({"role": "user", "content": prompt})

        url = urljoin(self.base_url, "api/chat")
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": float(temperature), "num_predict": int(max_tokens)},
        }

        httpx = _require_httpx()
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            detail = self._extract_error_detail(exc.response)
            raise RuntimeError(f"Ollama HTTP error: {exc.response.status_code} {detail}") from exc
        except httpx.RequestError as exc:
            raise RuntimeError(f"Ollama request failed: {exc}") from exc

        message = data.get("message") if isinstance(data, dict) else None
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip()

        if isinstance(data, dict) and isinstance(data.get("response"), str):
            return str(data["response"]).strip()

        raise RuntimeError(f"Unexpected Ollama response payload: {json.dumps(data)[:500]}")

    @staticmethod
    def _extract_error_detail(response: Any) -> str:
        try:
            body = response.json()
            if isinstance(body, dict) and "error" in body:
                return str(body["error"])
        except Exception:  # noqa: BLE001
            logger.debug("Could not parse Ollama error JSON.")
        try:
            return response.text[:400]
        except Exception as exc:  # noqa: BLE001
            return f"<unreadable body: {exc}>"
