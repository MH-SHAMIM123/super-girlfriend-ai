"""
Launch and terminate desktop applications using OS-native primitives.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

import psutil

if TYPE_CHECKING:
    from girlfriend.core.command_center import CommandContext, CommandResult

logger = logging.getLogger(__name__)


@dataclass
class LaunchOutcome:
    message: str
    emotion: str


def launch_application(name: str) -> LaunchOutcome:
    """Best-effort launch using PATH resolution and OS-specific starters."""
    target = name.strip()
    if not target:
        return LaunchOutcome("Tell me which app to open.", "thinking")

    lowered = target.lower()
    alias_map = {
        "chrome": "chrome",
        "google chrome": "chrome",
        "edge": "msedge",
        "microsoft edge": "msedge",
        "firefox": "firefox",
        "notepad": "notepad",
        "calculator": "calc" if sys.platform.startswith("win") else "Calculator",
        "calc": "calc" if sys.platform.startswith("win") else "Calculator",
        "explorer": "explorer",
        "file explorer": "explorer",
        "spotify": "spotify",
        "code": "code",
        "vscode": "code",
        "visual studio code": "code",
        "cmd": "cmd",
        "terminal": "wt" if sys.platform.startswith("win") else "Terminal",
        "powershell": "powershell",
        "word": "winword",
        "excel": "excel",
        "outlook": "outlook",
    }
    resolved = alias_map.get(lowered, lowered)

    if sys.platform.startswith("win"):
        exe = shutil.which(resolved)
        if exe:
            try:
                subprocess.Popen([exe], close_fds=True)
            except OSError as exc:
                logger.exception("Launch failed: %s", exc)
                return LaunchOutcome(f"I could not start {target}: {exc}", "sad")
        else:
            try:
                subprocess.Popen(
                    ["cmd", "/c", "start", "", resolved],
                    shell=False,
                    close_fds=True,
                )
            except OSError as exc:
                logger.exception("Start command failed: %s", exc)
                return LaunchOutcome(f"I could not start {target}: {exc}", "sad")
    elif sys.platform == "darwin":
        try:
            subprocess.Popen(["open", "-a", resolved], close_fds=True)
        except OSError as exc:
            logger.exception("macOS open failed: %s", exc)
            return LaunchOutcome(f"I could not start {target}: {exc}", "sad")
    else:
        exe = shutil.which(resolved)
        if not exe:
            return LaunchOutcome(f"I could not find {target} on PATH.", "thinking")
        try:
            subprocess.Popen([exe], close_fds=True)
        except OSError as exc:
            logger.exception("Launch failed: %s", exc)
            return LaunchOutcome(f"I could not start {target}: {exc}", "sad")

    return LaunchOutcome(f"Launching {target} now.", "happy")


def _close_processes_by_name(name: str) -> tuple[int, list[str]]:
    needle = name.lower().strip()
    killed = 0
    notes: list[str] = []
    for proc in psutil.process_iter(attrs=["pid", "name"]):
        try:
            pname = (proc.info.get("name") or "").lower()
            if needle and needle in pname:
                proc.kill()
                killed += 1
                notes.append(f"Stopped {proc.info.get('name')} (pid {proc.pid}).")
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
        except Exception as exc:  # noqa: BLE001
            logger.debug("Process iteration issue: %s", exc)
    return killed, notes


def try_handle(ctx: "CommandContext", text: str) -> Optional["CommandResult"]:
    from girlfriend.core.command_center import CommandResult

    raw = text.strip()
    low = raw.lower()

    open_match = re.match(r"^open\s+(.+)$", low)
    if open_match:
        app_name = raw[4:].strip()
        outcome = launch_application(app_name)
        return CommandResult(True, outcome.message, outcome.emotion, "app_launcher")

    close_match = re.match(r"^close\s+(.+)$", low)
    if close_match:
        app_name = raw[5:].strip()
        killed, notes = _close_processes_by_name(app_name)
        if killed == 0:
            return CommandResult(
                True,
                f"I could not find a running process matching {app_name!r}.",
                "thinking",
                "app_launcher",
            )
        detail = " ".join(notes[:5])
        if len(notes) > 5:
            detail += f" ...and {len(notes) - 5} more."
        return CommandResult(
            True,
            f"Closed {killed} matching process(es). {detail}",
            "happy",
            "app_launcher",
        )

    return None
