"""
OpenAI chat completions bridge with API key validation.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class OpenAIBridge:
    model: str = "gpt-4o-mini"
    api_key: Optional[str] = None
    organization: Optional[str] = None

    def __post_init__(self) -> None:
        from girlfriend.core.security import SecurityManager

        self.api_key = (self.api_key or SecurityManager.get_optional_secret("OPENAI_API_KEY") or "").strip()
        self.organization = (
            self.organization or SecurityManager.get_optional_secret("OPENAI_ORG_ID") or None
        )
        if self.organization is not None:
            self.organization = self.organization.strip() or None
        env_model = (SecurityManager.get_env("OPENAI_MODEL") or "").strip()
        if env_model:
            self.model = env_model
        else:
            self.model = str(self.model or "gpt-4o-mini").strip()

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def health_check(self) -> dict[str, Any]:
        if not self.is_configured():
            return {"ok": False, "configured": False, "error": "OPENAI_API_KEY is not set."}
        try:
            from openai import OpenAI  # type: ignore import-not-found

            client = OpenAI(api_key=self.api_key, organization=self.organization)
            models = client.models.list()
            first = next(iter(models.data), None)
            return {
                "ok": True,
                "configured": True,
                "sample_model": getattr(first, "id", ""),
            }
        except Exception as exc:  # noqa: BLE001
            logger.info("OpenAI health check failed: %s", exc)
            return {"ok": False, "configured": True, "error": str(exc)}

    def generate(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        temperature: float = 0.65,
        max_tokens: int = 1024,
    ) -> str:
        if not self.is_configured():
            raise RuntimeError("OPENAI_API_KEY is not configured.")

        try:
            from openai import OpenAI  # type: ignore import-not-found
        except ImportError as exc:
            raise RuntimeError("openai package is not installed.") from exc

        client = OpenAI(api_key=self.api_key, organization=self.organization)
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        try:
            completion = client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=float(temperature),
                max_tokens=int(max_tokens),
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"OpenAI generation failed: {exc}") from exc

        choice = completion.choices[0].message
        content = choice.content or ""
        if not str(content).strip():
            raise RuntimeError("OpenAI returned an empty message.")
        return str(content).strip()
