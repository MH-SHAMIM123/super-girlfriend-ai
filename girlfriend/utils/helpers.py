"""Small filesystem and JSON helpers used across the app."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional


def project_root() -> Path:
    """Return repository root (parent of the ``girlfriend`` package)."""
    return Path(__file__).resolve().parent.parent.parent


def package_data_dir() -> Path:
    """Runtime data directory (SQLite, JSON, logs)."""
    return Path(__file__).resolve().parent.parent / "data"


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_json_file(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json_file(path: Path, payload: Any) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def safe_int(value: Optional[str], default: int = 0) -> int:
    if value is None:
        return default
    try:
        return int(str(value).strip())
    except ValueError:
        return default


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def join_under(base: Path, *parts: str) -> Path:
    p = base
    for part in parts:
        p = p / part
    return p


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}
