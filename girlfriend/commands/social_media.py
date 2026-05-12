"""
Social surfaces open in the browser; messaging automation stays user-driven.
"""

from __future__ import annotations

import logging
import re
import urllib.parse
import webbrowser
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from girlfriend.core.command_center import CommandContext, CommandResult

logger = logging.getLogger(__name__)


def _open(url: str) -> None:
    webbrowser.open(url)


def try_handle(ctx: "CommandContext", text: str) -> Optional["CommandResult"]:
    from girlfriend.commands import girlfriend_emotions
    from girlfriend.core.command_center import CommandResult

    raw = text.strip()
    low = raw.lower()

    m_wa = re.match(r"^send whatsapp to\s+(.+)$", raw, flags=re.IGNORECASE)
    if m_wa:
        target = m_wa.group(1).strip()
        digits = re.sub(r"\D+", "", target)
        if len(digits) >= 8:
            url = f"https://wa.me/{digits}"
            _open(url)
            return CommandResult(
                True,
                f"I opened WhatsApp compose for +{digits}. Finish the message there.",
                girlfriend_emotions.EMOTION_LISTENING,
                "social_media",
            )
        query = urllib.parse.quote(target)
        _open(f"https://web.whatsapp.com/send?text={query}")
        return CommandResult(
            True,
            "I opened WhatsApp Web with your text prefilled as the message body.",
            girlfriend_emotions.EMOTION_LISTENING,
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
