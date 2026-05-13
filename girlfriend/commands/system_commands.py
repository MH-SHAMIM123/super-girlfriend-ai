"""
System-level controls: profile capture, timers, screenshots, lock, volume, logs.
"""

from __future__ import annotations

import ctypes
import datetime as dt
import logging
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

if TYPE_CHECKING:
    from girlfriend.core.command_center import CommandContext, CommandResult

logger = logging.getLogger(__name__)

_timer_lock = threading.RLock()
_active_timers: dict[str, threading.Timer] = {}
_reminder_lock = threading.RLock()
_active_reminders: dict[str, threading.Timer] = {}


def _schedule_named_timer(
    store: dict[str, threading.Timer],
    lock: threading.RLock,
    delay_seconds: float,
    speak: Callable[[str], None],
    utterance: str,
) -> str:
    tid = str(uuid.uuid4())

    def _fire() -> None:
        try:
            speak(utterance)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Timer speak failed: %s", exc)
        with lock:
            store.pop(tid, None)

    timer = threading.Timer(delay_seconds, _fire)
    timer.daemon = True
    with lock:
        store[tid] = timer
    timer.start()
    return tid


def _windows_volume_command(command_id: int) -> None:
    WM_APPCOMMAND = 0x0319
    HWND_BROADCAST = 0xFFFF
    lparam = ctypes.c_long(command_id << 16)
    ctypes.windll.user32.PostMessageW(HWND_BROADCAST, WM_APPCOMMAND, 0, lparam)


def _darwin_set_volume_relative(up: bool) -> None:
    delta = 8 if up else -8
    script = f"tell application \"System Events\" to set volume output volume ((output volume of (get volume settings)) + {delta}) as integer)"
    subprocess.run(
        ["osascript", "-e", script],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )


def _darwin_volume_mute() -> None:
    subprocess.run(
        ["osascript", "-e", "set volume with output muted"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )


def _linux_volume_step(up: bool) -> None:
    sign = "+" if up else "-"
    subprocess.run(
        ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"5%{sign}"],
        check=False,
        capture_output=True,
        text=True,
        timeout=8,
    )


def _linux_volume_mute_toggle() -> None:
    subprocess.run(
        ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"],
        check=False,
        capture_output=True,
        text=True,
        timeout=8,
    )


def _adjust_volume(direction: str) -> str:
    d = direction.lower().strip()
    if sys.platform.startswith("win"):
        if d == "up":
            for _ in range(3):
                _windows_volume_command(10)
        elif d == "down":
            for _ in range(3):
                _windows_volume_command(9)
        elif d == "mute":
            _windows_volume_command(8)
        else:
            return "Say volume up, volume down, or mute."
        return f"Adjusted volume: {d}."
    if sys.platform == "darwin":
        if d == "mute":
            _darwin_volume_mute()
            return "Muted audio output."
        if d == "up":
            _darwin_set_volume_relative(True)
            return "Raised macOS volume."
        if d == "down":
            _darwin_set_volume_relative(False)
            return "Lowered macOS volume."
        return "Say volume up, volume down, or mute."
    if d == "mute":
        _linux_volume_mute_toggle()
        return "Toggled mute via PulseAudio."
    if d in {"up", "down"}:
        _linux_volume_step(d == "up")
        return f"Adjusted PulseAudio volume {d}."
    return "Say volume up, volume down, or mute."


def _lock_screen() -> str:
    if sys.platform.startswith("win"):
        subprocess.run(
            ["rundll32.exe", "user32.dll,LockWorkStation"],
            check=False,
            shell=False,
        )
        return "Workstation locked."
    if sys.platform == "darwin":
        subprocess.run(
            [
                "/System/Library/CoreServices/Menu Extras/User.menu/Contents/Resources/CGSession",
                "-suspend",
            ],
            check=False,
        )
        return "Session suspended (lock screen)."
    subprocess.run(["loginctl", "lock-session"], check=False)
    return "Session lock requested via loginctl."


def _capture_webcam_to_jpeg(out_path: Path) -> tuple[bool, str]:
    """
    Grab a single frame from the default webcam and save as JPEG.

    Returns (success, error_message). On success, error_message is empty.
    """
    try:
        import cv2  # type: ignore import-not-found
    except ImportError as exc:
        logger.warning("OpenCV import failed: %s", exc)
        return False, (
            "OpenCV is not installed, so I cannot use the webcam. "
            "Run: pip install opencv-python"
        )

    cap = None
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return False, (
                "I could not open your webcam. Plug in a camera, close other apps "
                "that might be using it, and try again."
            )
        ok, frame = cap.read()
        if not ok or frame is None:
            return False, (
                "The webcam opened but I could not read a frame. Try again in a moment."
            )
        if not cv2.imwrite(str(out_path), frame):
            return False, "I read a frame but could not save the image file."
    except Exception as exc:  # noqa: BLE001
        logger.exception("Webcam capture failed")
        return False, f"Camera error: {exc}"
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception as release_exc:  # noqa: BLE001
                logger.debug("VideoCapture release failed: %s", release_exc)

    return True, ""


def _take_screenshot(folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time())
    path = folder / f"screenshot_{stamp}.png"
    try:
        import pyautogui  # type: ignore import-not-found

        image = pyautogui.screenshot()
        image.save(str(path))
    except Exception as exc:  # noqa: BLE001
        logger.exception("Screenshot failed: %s", exc)
        raise RuntimeError(f"Screenshot failed: {exc}") from exc
    return str(path.resolve())


def _read_recent_application_events() -> str:
    if not sys.platform.startswith("win"):
        return (
            "Live notification text is OS-specific. "
            "On Windows I can read recent Application log lines; "
            "on other platforms open your notification center manually."
        )
    try:
        completed = subprocess.run(
            ["wevtutil", "qe", "Application", "/c:6", "/f:text", "/rd:true"],
            check=False,
            capture_output=True,
            text=True,
            timeout=12,
        )
    except OSError as exc:
        return f"Could not query the event log: {exc}"
    if completed.returncode != 0:
        tail = (completed.stderr or completed.stdout or "").strip()
        return f"Event log query failed ({completed.returncode}): {tail[:400]}"
    body = (completed.stdout or "").strip()
    if not body:
        return "The Application log returned no recent text entries."
    clipped = body[:3500]
    return "Recent Application log lines (closest portable signal to system messages):\n" + clipped


def _parse_clock_target(raw_time: str, now: dt.datetime) -> Optional[dt.datetime]:
    m = re.match(
        r"^(\d{1,2}):(\d{2})(?:\s*(am|pm))?$",
        raw_time.strip(),
        flags=re.IGNORECASE,
    )
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2))
    meridiem = (m.group(3) or "").lower()
    if meridiem == "pm" and hour != 12:
        hour += 12
    if meridiem == "am" and hour == 12:
        hour = 0
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += dt.timedelta(days=1)
    return target


def try_handle(ctx: "CommandContext", text: str) -> Optional["CommandResult"]:
    from girlfriend.commands import girlfriend_emotions
    from girlfriend.core.command_center import CommandResult

    raw = text.strip()
    low = raw.lower()

    m_name = re.match(r"^my name is\s+(.+)$", raw, flags=re.IGNORECASE)
    if m_name:
        name = m_name.group(1).strip().strip(".")
        ctx.memory.update_profile_field("name", name)
        return CommandResult(
            True,
            f"I'll remember that your name is {name}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "system_commands",
        )

    if re.search(r"^what is my name\??$", low):
        prof = ctx.memory.get_primary_profile()
        name = prof.name if prof and prof.name else "unknown"
        return CommandResult(
            True,
            f"Your name on file is {name}.",
            girlfriend_emotions.EMOTION_LISTENING,
            "system_commands",
        )

    m_bday = re.match(
        r"^remember my birthday is\s+(.+)$", raw, flags=re.IGNORECASE
    )
    if m_bday:
        value = m_bday.group(1).strip().rstrip(".")
        ctx.memory.update_profile_field("birthday", value)
        return CommandResult(
            True,
            f"I saved your birthday as {value}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "system_commands",
        )

    if re.search(r"^when is my birthday\??$", low):
        prof = ctx.memory.get_primary_profile()
        b = prof.birthday if prof else None
        if not b:
            return CommandResult(
                True,
                "I do not have your birthday stored yet.",
                girlfriend_emotions.EMOTION_THINKING,
                "system_commands",
            )
        return CommandResult(
            True,
            f"Your birthday on file is {b}.",
            girlfriend_emotions.EMOTION_LISTENING,
            "system_commands",
        )

    m_age = re.match(r"^i am\s+(\d{1,3})\s+years old\.?$", raw, flags=re.IGNORECASE)
    if m_age:
        age_val = int(m_age.group(1))
        ctx.memory.update_profile_field("age", age_val)
        return CommandResult(
            True,
            f"I noted that you are {age_val} years old.",
            girlfriend_emotions.EMOTION_HAPPY,
            "system_commands",
        )

    m_color = re.match(
        r"^my favorite color is\s+(.+)$", raw, flags=re.IGNORECASE
    )
    if m_color:
        color = m_color.group(1).strip().rstrip(".")
        ctx.memory.update_profile_field("favorite_color", color)
        ctx.memory.upsert_preference("favorite_color", color)
        return CommandResult(
            True,
            f"{color} is a beautiful favorite. Saved.",
            girlfriend_emotions.EMOTION_HAPPY,
            "system_commands",
        )

    m_hobby = re.match(r"^i love\s+(.+)$", raw, flags=re.IGNORECASE)
    if m_hobby:
        hobby = m_hobby.group(1).strip().rstrip(".")
        if hobby.lower() in {"you", "you.", "you!"}:
            return None
        ctx.memory.upsert_fact("hobby", hobby, confidence=90)
        return CommandResult(
            True,
            f"I love that you love {hobby}. I'll remember.",
            girlfriend_emotions.EMOTION_LOVING,
            "system_commands",
        )

    if re.search(r"^tell me something about me\.?$", low):
        fact = ctx.memory.random_fact()
        prof = ctx.memory.get_primary_profile()
        bits: list[str] = []
        if prof and prof.name:
            bits.append(f"You are {prof.name}.")
        if fact:
            bits.append(f"One fact I stored: {fact[0]} is {fact[1]}.")
        if not bits:
            bits.append("I am still learning about you—tell me more anytime.")
        return CommandResult(
            True,
            " ".join(bits),
            girlfriend_emotions.EMOTION_LISTENING,
            "system_commands",
        )

    if re.search(r"^what time is it\??$", low):
        now = dt.datetime.now().strftime("%I:%M %p on %A, %B %d")
        return CommandResult(
            True,
            f"It is {now}.",
            girlfriend_emotions.EMOTION_NEUTRAL,
            "system_commands",
        )

    if "take a screenshot" in low:
        try:
            path = _take_screenshot(ctx.data_dir / "screenshots")
        except RuntimeError as exc:
            return CommandResult(True, str(exc), girlfriend_emotions.EMOTION_SAD, "system_commands")
        return CommandResult(
            True,
            f"Screenshot saved to {path}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "system_commands",
        )

    if "lock my computer" in low or "lock my screen" in low or "lock the computer" in low:
        msg = _lock_screen()
        return CommandResult(True, msg, girlfriend_emotions.EMOTION_LISTENING, "system_commands")

    if low in ("mute", "mute audio", "mute volume") or "volume mute" in low:
        msg = _adjust_volume("mute")
        return CommandResult(True, msg, girlfriend_emotions.EMOTION_NEUTRAL, "system_commands")
    if "volume up" in low:
        msg = _adjust_volume("up")
        return CommandResult(True, msg, girlfriend_emotions.EMOTION_NEUTRAL, "system_commands")
    if "volume down" in low:
        msg = _adjust_volume("down")
        return CommandResult(True, msg, girlfriend_emotions.EMOTION_NEUTRAL, "system_commands")

    m_timer = re.match(
        r"^set a timer for\s+(\d+)\s*(minute|minutes|second|seconds)\b",
        low,
    )
    if m_timer:
        amount = int(m_timer.group(1))
        unit = m_timer.group(2)
        mult = 60.0 if unit.startswith("minute") else 1.0
        delay = max(1.0, amount * mult)
        label = f"{amount} {unit}"
        _schedule_named_timer(
            _active_timers,
            _timer_lock,
            delay,
            ctx.speak,
            f"Timer finished: {label}.",
        )
        return CommandResult(
            True,
            f"Timer set for {label}. I'll announce when it is done.",
            girlfriend_emotions.EMOTION_HAPPY,
            "system_commands",
        )

    m_rem_in = re.match(
        r"^remind me in\s+(\d+)\s*(minute|minutes|second|seconds)\s+to\s+(.+)$",
        low,
    )
    if m_rem_in:
        amount = int(m_rem_in.group(1))
        unit = m_rem_in.group(2)
        task = m_rem_in.group(3).strip().rstrip(".")
        mult = 60.0 if unit.startswith("minute") else 1.0
        delay = max(1.0, amount * mult)
        _schedule_named_timer(
            _active_reminders,
            _reminder_lock,
            delay,
            ctx.speak,
            f"Reminder: {task}",
        )
        return CommandResult(
            True,
            f"I will remind you in {amount} {unit} to {task}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "system_commands",
        )

    m_rem_at = re.match(
        r"^remind me at\s+(.+?)\s+to\s+(.+)$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_rem_at:
        clock = m_rem_at.group(1).strip()
        task = m_rem_at.group(2).strip()
        now = dt.datetime.now()
        target = _parse_clock_target(clock, now)
        if not target:
            return CommandResult(
                True,
                "I need a time like 3:30 pm or 15:30 after remind me at.",
                girlfriend_emotions.EMOTION_THINKING,
                "system_commands",
            )
        delay = max(1.0, (target - now).total_seconds())
        _schedule_named_timer(
            _active_reminders,
            _reminder_lock,
            delay,
            ctx.speak,
            f"Reminder for {target.strftime('%I:%M %p')}: {task}",
        )
        return CommandResult(
            True,
            f"Reminder scheduled for {target.strftime('%I:%M %p')} to {task}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "system_commands",
        )

    if "read my notifications" in low:
        body = _read_recent_application_events()
        return CommandResult(
            True,
            body,
            girlfriend_emotions.EMOTION_LISTENING,
            "system_commands",
        )

    if re.search(r"\blook at me\b", low):
        from girlfriend.ai_models.gemini_bridge import GeminiBridge

        out_path = ctx.data_dir / "temp_vision.jpg"
        ok, err = _capture_webcam_to_jpeg(out_path)
        if not ok:
            return CommandResult(
                True,
                err,
                girlfriend_emotions.EMOTION_SAD,
                "system_commands",
            )
        try:
            bridge = GeminiBridge()
            description = bridge.describe_scene_from_image(out_path)
        except RuntimeError as exc:
            logger.info("Vision description failed: %s", exc)
            return CommandResult(
                True,
                str(exc),
                girlfriend_emotions.EMOTION_THINKING,
                "system_commands",
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected vision error")
            return CommandResult(
                True,
                f"I could not analyze the image: {exc}",
                girlfriend_emotions.EMOTION_SAD,
                "system_commands",
            )
        return CommandResult(
            True,
            description,
            girlfriend_emotions.EMOTION_LISTENING,
            "system_commands",
        )

    return None
