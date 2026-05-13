"""Small filesystem and JSON helpers used across the app."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional


def project_root() -> Path:
    """Return repository root (parent of the ``girlfriend`` package)."""
    return Path(__file__).resolve().parent.parent.parent


def runtime_data_dir() -> Path:
    """
    Writable per-user data directory (SQLite, JSON, logs, temp vision).

    Matches ``MemorySystem`` layout. When running under PyInstaller, defaults to a
    user-writable location unless ``SGF_DATA_DIR`` is set.
    """
    import os
    import sys

    override = os.environ.get("SGF_DATA_DIR", "").strip()
    if override:
        base = Path(override).expanduser().resolve()
        base.mkdir(parents=True, exist_ok=True)
        return base
    if getattr(sys, "frozen", False):
        if sys.platform.startswith("win"):
            root = os.environ.get("LOCALAPPDATA") or str(Path.home())
            base = Path(root) / "SuperGirlfriend" / "data"
        elif sys.platform == "darwin":
            base = Path.home() / "Library" / "Application Support" / "SuperGirlfriend" / "data"
        else:
            base = Path.home() / ".local" / "share" / "supergirlfriend" / "data"
        base.mkdir(parents=True, exist_ok=True)
        return base
    return Path(__file__).resolve().parent.parent / "data"


def package_data_dir() -> Path:
    """Alias for ``runtime_data_dir`` (settings.json, sidecar JSON, etc.)."""
    return runtime_data_dir()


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
