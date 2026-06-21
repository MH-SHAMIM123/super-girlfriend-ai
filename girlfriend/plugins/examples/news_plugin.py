"""
Example news headline plugin using the BBC UK RSS feed.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from typing import Optional, Tuple

import requests

from girlfriend.plugins.plugin_manager import PluginContext
from girlfriend.services.module_registry import ModuleRegistry

logger = logging.getLogger(__name__)

PRIORITY = 16


def handle_news(_ctx: PluginContext, text: str) -> Optional[Tuple[str, str]]:
    low = text.lower().strip()
    if not (
        "what's the news today" in low
        or "what is the news today" in low
        or "latest headlines" in low
    ):
        return None
    try:
        resp = requests.get("https://feeds.bbci.co.uk/news/rss.xml", timeout=12)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        channel = root.find("channel")
        if channel is None:
            return "News feed was missing channel data.", "thinking"
        titles: list[str] = []
        for item in channel.findall("item")[:5]:
            t = item.findtext("title")
            if t:
                titles.append(t.strip())
    except Exception as exc:  # noqa: BLE001
        logger.exception("News plugin failure: %s", exc)
        return f"I could not fetch headlines: {exc}", "sad"
    if not titles:
        return "No headlines parsed from the feed.", "thinking"
    body = "\n".join(f"• {t}" for t in titles)
    return f"Latest headlines:\n{body}", "listening"


def register(registry: ModuleRegistry) -> None:
    registry.register_message_handler("news", PRIORITY, handle_news)
