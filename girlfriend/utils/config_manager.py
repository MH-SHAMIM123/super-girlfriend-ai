"""Load and merge ``settings.json`` with environment variables."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Optional

from girlfriend.utils.helpers import package_data_dir, read_json_file, write_json_file


class ConfigManager:
    """Typed-ish access to persisted UI and model preferences."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or (package_data_dir() / "settings.json")
        self._data: dict[str, Any] = read_json_file(
            self.path,
            {
                "theme": "aura",
                "primary_model": "auto",
                "require_wake_word": False,
                "wake_phrases": [
                    "হেই সুপার গার্লফ্রেন্ড",
                    "super girlfriend",
                    "hey super girlfriend",
                ],
                "voice_enabled": True,
                "stt_engine": "google",
                "stt_language": "bn-BD",
                "tts_engine": "edge",
                "tts_voice": "bn-BD-NabanitaNeural",
                "vosk_model_path": "",
                "window_width": 1920,
                "window_height": 1080,
                "summarize_threshold": 1000,
                "post_summarize_keep": 200,
                "smart_home_webhook_url": "",
            },
        )
        self.merge_defaults({})
        self.ensure_canonical_theme()

    def ensure_canonical_theme(self) -> str:
        """Normalize legacy theme ids and persist aura as the default shell."""
        from girlfriend.ui.themes.theme_provider import normalize_theme

        raw = str(self._data.get("theme", "aura") or "aura")
        canonical = normalize_theme(raw)
        if raw != canonical:
            self._data["theme"] = canonical
            self.save()
        return canonical

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def get_bool(self, key: str, default: bool = False) -> bool:
        val = self.get(key, default)
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            return val.strip().lower() in {"1", "true", "yes", "on"}
        return bool(val)

    def get_int(self, key: str, default: int) -> int:
        val = self.get(key, default)
        try:
            return int(val)
        except (TypeError, ValueError):
            return default

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value
        self.save()

    def save(self) -> None:
        write_json_file(self.path, self._data)

    def snapshot(self) -> dict[str, Any]:
        return deepcopy(self._data)

    def merge_defaults(self, defaults: dict[str, Any]) -> None:
        changed = False
        for k, v in defaults.items():
            if k not in self._data:
                self._data[k] = v
                changed = True
        if changed:
            self.save()
