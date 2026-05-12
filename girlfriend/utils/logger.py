"""Central logging configuration with rotating file output."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from girlfriend.utils.helpers import ensure_dir, package_data_dir


def setup_logging(
    *,
    log_path: Optional[Path] = None,
    level: int = logging.INFO,
    max_bytes: int = 2_000_000,
    backup_count: int = 5,
) -> None:
    """Idempotent root configuration: console + rotating ``app.log``."""
    root = logging.getLogger()
    if getattr(root, "_sgf_configured", False):
        return

    root.setLevel(level)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    stream = logging.StreamHandler(sys.stdout)
    stream.setLevel(level)
    stream.setFormatter(fmt)
    root.addHandler(stream)

    path = log_path or (ensure_dir(package_data_dir() / "logs") / "app.log")
    ensure_dir(path.parent)
    file_handler = RotatingFileHandler(
        str(path),
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)

    root._sgf_configured = True  # type: ignore[attr-defined]
