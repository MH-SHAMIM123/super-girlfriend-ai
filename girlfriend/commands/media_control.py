"""
Global media hotkeys using Windows APPCOMMAND, macOS AppleScript, Linux playerctl,
or the keyboard package as a final fallback.
"""

from __future__ import annotations

import logging
import re
import subprocess
import sys
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from girlfriend.core.command_center import CommandContext, CommandResult

logger = logging.getLogger(__name__)


def _windows_media_command(command_id: int) -> None:
    import ctypes

    WM_APPCOMMAND = 0x0319
    HWND_BROADCAST = 0xFFFF
    lparam = ctypes.c_long(command_id << 16)
    ctypes.windll.user32.PostMessageW(HWND_BROADCAST, WM_APPCOMMAND, 0, lparam)


def _darwin_media_applescript(command: str) -> tuple[bool, str]:
    scripts: list[str] = []
    if command == "playpause":
        scripts = [
            'tell application "Spotify" to playpause',
            'tell application "Music" to playpause',
        ]
    elif command == "next":
        scripts = [
            'tell application "Spotify" to next track',
            'tell application "Music" to next track',
        ]
    elif command == "previous":
        scripts = [
            'tell application "Spotify" to previous track',
            'tell application "Music" to back track',
        ]
    for script in scripts:
        completed = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        if completed.returncode == 0:
            return True, f"Executed AppleScript: {script}"
        logger.debug("AppleScript failed (%s): %s", completed.returncode, completed.stderr)
    return False, "No responding Spotify/Music instance for AppleScript control."


def _linux_playerctl(subcommand: str) -> tuple[bool, str]:
    completed = subprocess.run(
        ["playerctl", subcommand],
        capture_output=True,
        text=True,
        timeout=8,
        check=False,
    )
    if completed.returncode == 0:
        return True, f"Ran playerctl {subcommand}."
    return False, (completed.stderr or completed.stdout or "playerctl failed").strip()


def _keyboard_media_send(action: str) -> str:
    a = action.lower().strip()
    try:
        import keyboard  # type: ignore import-not-found
    except ImportError as exc:
        return (
            "Install the keyboard package or use an OS-specific media integration. "
            f"({exc})"
        )
    try:
        if a in {"play", "pause", "play pause", "play/pause", "playpause"}:
            keyboard.send("play/pause media")
            return "Sent play/pause via keyboard library."
        if a in {"next", "skip", "next track"}:
            keyboard.send("next track media")
            return "Sent next track via keyboard library."
        if a in {"previous", "prev", "last track"}:
            keyboard.send("previous track media")
            return "Sent previous track via keyboard library."
    except ValueError as exc:
        logger.exception("keyboard.send rejected key name: %s", exc)
        return f"keyboard.send rejected the media key mapping: {exc}"
    except Exception as exc:  # noqa: BLE001
        logger.exception("keyboard.send failed: %s", exc)
        return f"keyboard.send failed: {exc}"
    return "Unsupported media action for keyboard fallback."


def _send_media(action: str) -> str:
    a = action.lower().strip()
    if sys.platform.startswith("win"):
        mapping = {
            "playpause": 14,
            "next": 11,
            "previous": 12,
            "stop": 13,
        }
        if a in {"play", "pause", "play pause", "play/pause", "playpause"}:
            _windows_media_command(mapping["playpause"])
            return "Sent Windows media play/pause."
        if a in {"next", "skip", "next track"}:
            _windows_media_command(mapping["next"])
            return "Sent Windows media next track."
        if a in {"previous", "prev", "last track"}:
            _windows_media_command(mapping["previous"])
            return "Sent Windows media previous track."
        if a == "stop":
            _windows_media_command(mapping["stop"])
            return "Sent Windows media stop."
        return "Unsupported media action for Windows."

    if sys.platform == "darwin":
        if a in {"play", "pause", "play pause", "play/pause", "playpause"}:
            ok, detail = _darwin_media_applescript("playpause")
            if ok:
                return detail
        elif a in {"next", "skip", "next track"}:
            ok, detail = _darwin_media_applescript("next")
            if ok:
                return detail
        elif a in {"previous", "prev", "last track"}:
            ok, detail = _darwin_media_applescript("previous")
            if ok:
                return detail

    if sys.platform.startswith("linux"):
        if a in {"play", "pause", "play pause", "play/pause", "playpause"}:
            ok, detail = _linux_playerctl("play-pause")
            if ok:
                return detail
        elif a in {"next", "skip", "next track"}:
            ok, detail = _linux_playerctl("next")
            if ok:
                return detail
        elif a in {"previous", "prev", "last track"}:
            ok, detail = _linux_playerctl("previous")
            if ok:
                return detail

    return _keyboard_media_send(a)


def try_handle(ctx: "CommandContext", text: str) -> Optional["CommandResult"]:
    from girlfriend.commands import girlfriend_emotions
    from girlfriend.core.command_center import CommandResult

    raw = text.strip()
    low = raw.lower()

    if re.fullmatch(r"play( music)?", low) or low in ("resume music", "resume media"):
        msg = _send_media("play")
        return CommandResult(True, msg, girlfriend_emotions.EMOTION_PLAYFUL, "media_control")

    if re.fullmatch(r"pause( music)?", low) or low in ("pause media", "pause music"):
        msg = _send_media("pause")
        return CommandResult(True, msg, girlfriend_emotions.EMOTION_NEUTRAL, "media_control")

    if low in ("next", "next track", "next song", "skip", "skip song"):
        msg = _send_media("next")
        return CommandResult(True, msg, girlfriend_emotions.EMOTION_PLAYFUL, "media_control")

    if low in ("previous", "previous track", "previous song", "last song", "go back"):
        msg = _send_media("previous")
        return CommandResult(True, msg, girlfriend_emotions.EMOTION_PLAYFUL, "media_control")

    return None
