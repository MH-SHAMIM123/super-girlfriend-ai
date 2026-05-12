"""
Filesystem helpers for common folders and quick navigation.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from girlfriend.core.command_center import CommandContext, CommandResult

logger = logging.getLogger(__name__)


def _reveal(path: Path) -> None:
    path = path.expanduser().resolve()
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def try_handle(ctx: "CommandContext", text: str) -> Optional["CommandResult"]:
    from girlfriend.commands import girlfriend_emotions
    from girlfriend.core.command_center import CommandResult

    raw = text.strip()
    low = raw.lower()

    if low in ("open my downloads", "open downloads folder", "open my download folder"):
        path = Path.home() / "Downloads"
        _reveal(path)
        return CommandResult(
            True,
            f"Opened your downloads folder at {path}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "file_manager",
        )

    if low in ("open my documents", "open documents folder"):
        path = Path.home() / "Documents"
        _reveal(path)
        return CommandResult(
            True,
            f"Opened documents at {path}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "file_manager",
        )

    m_open = re.match(r"^open folder\s+(.+)$", raw, flags=re.IGNORECASE)
    if m_open:
        target = Path(m_open.group(1).strip()).expanduser()
        if not target.exists():
            return CommandResult(
                True,
                f"I could not find folder {target}.",
                girlfriend_emotions.EMOTION_THINKING,
                "file_manager",
            )
        _reveal(target)
        return CommandResult(
            True,
            f"Opened folder {target}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "file_manager",
        )

    m_create = re.match(r"^create folder\s+(.+)$", raw, flags=re.IGNORECASE)
    if m_create:
        target = Path(m_create.group(1).strip()).expanduser()
        target.mkdir(parents=True, exist_ok=True)
        return CommandResult(
            True,
            f"Folder ready at {target.resolve()}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "file_manager",
        )

    if low.startswith("list files in "):
        folder = Path(raw[len("list files in ") :].strip()).expanduser()
        if not folder.is_dir():
            return CommandResult(
                True,
                f"{folder} is not a directory I can list.",
                girlfriend_emotions.EMOTION_THINKING,
                "file_manager",
            )
        entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())[:40]
        lines = [f"{'DIR ' if p.is_dir() else 'FILE'} {p.name}" for p in entries]
        body = "\n".join(lines) if lines else "(empty folder)"
        return CommandResult(
            True,
            f"Contents of {folder}:\n{body}",
            girlfriend_emotions.EMOTION_LISTENING,
            "file_manager",
        )

    return None
