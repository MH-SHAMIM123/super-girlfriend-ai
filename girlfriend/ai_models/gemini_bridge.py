"""
Google Gemini bridge with explicit API key validation.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Union

logger = logging.getLogger(__name__)


@dataclass
class GeminiBridge:
    model_name: str = "gemini-2.5-flash"
    api_key: Optional[str] = None

    def __post_init__(self) -> None:
        from girlfriend.core.security import SecurityManager

        self.api_key = (self.api_key or SecurityManager.get_optional_secret("GEMINI_API_KEY") or "").strip()
        env_model = (SecurityManager.get_env("GEMINI_MODEL") or "").strip()
        self.model_name = env_model or str(self.model_name or "gemini-2.5-flash").strip()

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def health_check(self) -> dict[str, Any]:
        if not self.is_configured():
            return {"ok": False, "configured": False, "error": "GEMINI_API_KEY is not set."}
        try:
            import google.generativeai as genai  # type: ignore import-not-found

            genai.configure(api_key=self.api_key)
            model = genai.GenerativeModel(self.model_name)
            resp = model.generate_content(
                "Reply with the single word: pong",
                generation_config={"max_output_tokens": 8, "temperature": 0.0},
            )
            text = self._extract_text(resp)
            return {
                "ok": bool(text),
                "configured": True,
                "probe_response": text[:32],
            }
        except Exception as exc:  # noqa: BLE001
            logger.info("Gemini health check failed: %s", exc)
            return {"ok": False, "configured": True, "error": str(exc)}

    def generate(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        temperature: float = 0.7,
        top_p: float = 0.9,
        max_tokens: int = 1024,
    ) -> str:
        if not self.is_configured():
            raise RuntimeError("GEMINI_API_KEY is not configured.")

        try:
            import google.generativeai as genai  # type: ignore import-not-found
        except ImportError as exc:
            raise RuntimeError(
                "google-generativeai is not installed. Install requirements.txt."
            ) from exc

        genai.configure(api_key=self.api_key)
        model = genai.GenerativeModel(self.model_name)

        parts: list[str] = []
        if system:
            parts.append(f"System:\n{system}\n")
        parts.append(f"User:\n{prompt}")
        full_prompt = "\n".join(parts)

        try:
            response = model.generate_content(
                full_prompt,
                generation_config={
                    "temperature": float(temperature),
                    "top_p": float(top_p),
                    "max_output_tokens": int(max_tokens),
                },
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Gemini generation failed: {exc}") from exc

        text = self._extract_text(response)
        if not text:
            raise RuntimeError("Gemini returned an empty response.")
        return text.strip()

    def describe_scene_from_image(
        self,
        image_path: Union[str, Path],
        *,
        instruction: Optional[str] = None,
        temperature: float = 0.55,
        max_tokens: int = 512,
    ) -> str:
        """
        Vision captioning: sends a local image file to Gemini with a short instruction.
        """
        if not self.is_configured():
            raise RuntimeError("GEMINI_API_KEY is not configured.")

        path = Path(image_path)
        if not path.is_file():
            raise RuntimeError(f"Image file not found: {path}")

        try:
            import google.generativeai as genai  # type: ignore import-not-found
        except ImportError as exc:
            raise RuntimeError(
                "google-generativeai is not installed. Install requirements.txt."
            ) from exc

        try:
            from PIL import Image as PILImage  # type: ignore import-not-found
        except ImportError as exc:
            raise RuntimeError(
                "Pillow is required for Gemini vision. Install requirements.txt."
            ) from exc

        from girlfriend.core.security import SecurityManager

        vision_model = (
            SecurityManager.get_env("GEMINI_VISION_MODEL") or self.model_name or "gemini-2.5-flash"
        ).strip()

        genai.configure(api_key=self.api_key)
        model = genai.GenerativeModel(vision_model)

        prompt = instruction or (
            "You are Super Girlfriend's eyes. Describe what you see in the webcam photo: "
            "the person if visible, clothing colors, lighting, background, and mood. "
            "Be warm and specific in 2–5 short sentences. If the image is dark or empty, say so."
        )

        try:
            pil_image = PILImage.open(path)
        except OSError as exc:
            raise RuntimeError(f"Could not read image: {exc}") from exc

        try:
            response = model.generate_content(
                [prompt, pil_image],
                generation_config={
                    "temperature": float(temperature),
                    "max_output_tokens": int(max_tokens),
                },
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Gemini vision request failed: {exc}") from exc

        text = self._extract_text(response)
        if not text:
            raise RuntimeError("Gemini vision returned an empty response.")
        return text.strip()

    @staticmethod
    def _extract_text(response: Any) -> str:
        try:
            return response.text or ""
        except Exception:  # noqa: BLE001
            logger.debug("Gemini response missing .text; attempting candidates.")
        try:
            candidates = getattr(response, "candidates", None) or []
            if not candidates:
                return ""
            content = getattr(candidates[0], "content", None)
            parts = getattr(content, "parts", None) if content else None
            if not parts:
                return ""
            texts: list[str] = []
            for part in parts:
                t = getattr(part, "text", None)
                if isinstance(t, str):
                    texts.append(t)
            return "".join(texts)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Failed to parse Gemini candidates: %s", exc)
            return ""
