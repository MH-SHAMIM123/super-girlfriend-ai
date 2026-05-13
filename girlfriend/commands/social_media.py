"""
Social surfaces and WhatsApp automation via ``pywhatkit`` (browser-based).

Multi-turn flow: ``Send WhatsApp to …`` → assistant asks for the message → user
replies with body → send runs on a background thread so the UI is not blocked.
Persist numbers with: ``save WhatsApp for Mom as +12025550123``.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import urllib.parse
import webbrowser
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from girlfriend.core.command_center import CommandContext, CommandResult

logger = logging.getLogger(__name__)

_PENDING_WA_PREF = "pending_whatsapp_send_v1"

# When set, do not treat these utterances as the WhatsApp body (other handlers own them).
_PENDING_BODY_BLOCKLIST = (
    "look at me",
    "take a screenshot",
    "lock my computer",
    "lock my screen",
    "lock the computer",
    "read my notifications",
    "send whatsapp to",
    "save whatsapp for",
    "volume up",
    "volume down",
    "volume mute",
    "mute audio",
    "mute volume",
    "set a timer for",
    "remind me in",
    "remind me at",
    "what time is it",
    "post on facebook",
    "read my whatsapp",
    "check facebook",
)


def _should_defer_pending_whatsapp(low: str) -> bool:
    return any(token in low for token in _PENDING_BODY_BLOCKLIST)


def _open(url: str) -> None:
    webbrowser.open(url)


def _normalize_wa_digits(raw: str) -> Optional[str]:
    digits = re.sub(r"\D+", "", (raw or "").strip())
    if len(digits) >= 8:
        return digits
    return None


def _wa_slug(label: str) -> str:
    return re.sub(r"\s+", " ", label.strip().lower())


def _fact_key_for_contact(name: str) -> str:
    return f"wa_phone:{_wa_slug(name)}"


def _start_whatsapp_send_thread(phone_digits: str, message: str, display: str) -> None:
    """Runs ``pywhatkit`` in a daemon thread (blocking browser automation)."""

    def _run() -> None:
        try:
            import pywhatkit as pwk  # type: ignore import-not-found
        except ImportError:
            logger.error("pywhatkit is not installed; cannot send WhatsApp.")
            return
        try:
            pwk.sendwhatmsg_instantly(
                phone_digits,
                message,
                wait_time=15,
                tab_close=True,
                close_time=5,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("WhatsApp send failed for %s: %s", display, exc)

    thread = threading.Thread(
        target=_run,
        name="WhatsAppSend",
        daemon=True,
    )
    thread.start()


def try_handle(ctx: "CommandContext", text: str) -> Optional["CommandResult"]:
    from girlfriend.commands import girlfriend_emotions
    from girlfriend.core.command_center import CommandResult

    raw = text.strip()
    low = raw.lower()

    pending_raw = (ctx.memory.get_preference(_PENDING_WA_PREF) or "").strip()

    if pending_raw and low in {
        "cancel",
        "cancel whatsapp",
        "cancel that",
        "never mind",
        "forget it",
    }:
        ctx.memory.upsert_preference(_PENDING_WA_PREF, "")
        return CommandResult(
            True,
            "Okay, I cancelled the WhatsApp draft.",
            girlfriend_emotions.EMOTION_NEUTRAL,
            "social_media",
        )

    m_save = re.match(
        r"^save whatsapp for\s+(.+?)\s+as\s+(.+)$",
        raw,
        flags=re.IGNORECASE,
    )
    if m_save:
        label = m_save.group(1).strip()
        phone_candidate = m_save.group(2).strip()
        phone = _normalize_wa_digits(phone_candidate)
        if not phone:
            return CommandResult(
                True,
                "I need a real phone number with country code, for example +12025550123.",
                girlfriend_emotions.EMOTION_THINKING,
                "social_media",
            )
        ctx.memory.upsert_fact(_fact_key_for_contact(label), phone, confidence=95)
        return CommandResult(
            True,
            f"I saved a WhatsApp number for {label}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "social_media",
        )

    m_wa = re.match(r"^send whatsapp to\s+(.+)$", raw, flags=re.IGNORECASE)
    if m_wa:
        target = m_wa.group(1).strip().rstrip(".")
        display = target
        phone = _normalize_wa_digits(target)
        if not phone:
            stored = ctx.memory.get_fact(_fact_key_for_contact(target))
            if stored:
                phone = _normalize_wa_digits(stored)
        if not phone:
            return CommandResult(
                True,
                f"I do not have a WhatsApp number for {target} yet. "
                f"Say: save WhatsApp for {target} as +countrycode number.",
                girlfriend_emotions.EMOTION_THINKING,
                "social_media",
            )
        payload: dict[str, Any] = {"phone": phone, "display": display}
        ctx.memory.upsert_preference(_PENDING_WA_PREF, json.dumps(payload, ensure_ascii=False))
        return CommandResult(
            True,
            f"What message would you like me to send to {display}?",
            girlfriend_emotions.EMOTION_LISTENING,
            "social_media",
        )

    if pending_raw:
        if _should_defer_pending_whatsapp(low):
            return None
        try:
            data = json.loads(pending_raw)
        except json.JSONDecodeError:
            ctx.memory.upsert_preference(_PENDING_WA_PREF, "")
            return None
        phone = str(data.get("phone", "")).strip()
        display = str(data.get("display", phone)).strip()
        if not phone:
            ctx.memory.upsert_preference(_PENDING_WA_PREF, "")
            return None
        body = raw.strip()
        if not body:
            return CommandResult(
                True,
                "Tell me the message to send, or say cancel.",
                girlfriend_emotions.EMOTION_LISTENING,
                "social_media",
            )
        _start_whatsapp_send_thread(phone, body, display)
        ctx.memory.upsert_preference(_PENDING_WA_PREF, "")
        return CommandResult(
            True,
            f"I started sending that to {display}. A browser tab should open; "
            "leave it in the foreground until the automation finishes.",
            girlfriend_emotions.EMOTION_HAPPY,
            "social_media",
        )

    if "read my whatsapp messages" in low:
        _open("https://web.whatsapp.com/")
        return CommandResult(
            True,
            "WhatsApp Web does not expose unread messages to this assistant. "
            "I opened the web client so you can review chats securely.",
            girlfriend_emotions.EMOTION_LISTENING,
            "social_media",
        )

    m_fb = re.match(r"^post on facebook:\s*(.+)$", raw, flags=re.IGNORECASE | re.DOTALL)
    if m_fb:
        status = m_fb.group(1).strip()
        encoded = urllib.parse.quote(status)
        url = "https://www.facebook.com/sharer/sharer.php?u=https://www.facebook.com&quote=" + encoded
        _open(url)
        return CommandResult(
            True,
            "I opened Facebook's share dialog with your text prefilled where supported.",
            girlfriend_emotions.EMOTION_HAPPY,
            "social_media",
        )

    if "check facebook notifications" in low:
        _open("https://www.facebook.com/notifications")
        return CommandResult(
            True,
            "Facebook notifications are only readable inside the site. I opened your notifications tab.",
            girlfriend_emotions.EMOTION_LISTENING,
            "social_media",
        )

    return None
