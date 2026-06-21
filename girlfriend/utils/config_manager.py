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
                "theme": "cyberpunk_glass",
                "primary_model": "auto",
                "require_wake_word": True,
                "voice_enabled": True,
                "window_width": 1280,
                "window_height": 800,
                "smart_home_webhook_url": "",
            },
        )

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
