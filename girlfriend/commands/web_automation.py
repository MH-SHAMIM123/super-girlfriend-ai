"""
Browser automation: search, media, news, and knowledge shortcuts.
"""

from __future__ import annotations

import logging
import re
import urllib.parse
import webbrowser
from typing import TYPE_CHECKING, Optional

import requests

if TYPE_CHECKING:
    from girlfriend.core.command_center import CommandContext, CommandResult

logger = logging.getLogger(__name__)


def _open_url(url: str) -> None:
    webbrowser.open(url)


def _geocode_city(name: str) -> Optional[tuple[float, float]]:
    try:
        resp = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": name, "count": 1, "language": "en", "format": "json"},
            timeout=12,
        )
        resp.raise_for_status()
        data = resp.json()
        results = data.get("results") or []
        if not results:
            return None
        lat = float(results[0]["latitude"])
        lon = float(results[0]["longitude"])
        return lat, lon
    except Exception as exc:  # noqa: BLE001
        logger.warning("Geocode failed: %s", exc)
        return None


def _weather_summary(city: str) -> str:
    coords = _geocode_city(city)
    if not coords:
        return f"I could not geocode {city!r}. Try another spelling."
    lat, lon = coords
    try:
        resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                "timezone": "auto",
            },
            timeout=12,
        )
        resp.raise_for_status()
        data = resp.json()
        cur = data.get("current", {})
        temp = cur.get("temperature_2m")
        hum = cur.get("relative_humidity_2m")
        wind = cur.get("wind_speed_10m")
        return (
            f"Weather in {city}: temperature {temp}°C, "
            f"humidity {hum}%, wind {wind} m/s."
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Weather fetch failed: %s", exc)
        return f"I could not fetch weather for {city}: {exc}"


def _news_headlines() -> str:
    try:
        resp = requests.get(
            "https://feeds.bbci.co.uk/news/rss.xml",
            timeout=12,
        )
        resp.raise_for_status()
        text = resp.text
    except Exception as exc:  # noqa: BLE001
        logger.exception("News fetch failed: %s", exc)
        return f"I could not download headlines: {exc}"
    try:
        import xml.etree.ElementTree as ET  # noqa: PLC0415

        root = ET.fromstring(text)
        channel = root.find("channel")
        if channel is None:
            return "News feed was missing a channel element."
        titles: list[str] = []
        for item in channel.findall("item")[:6]:
            title_el = item.find("title")
            if title_el is not None and title_el.text:
                titles.append(title_el.text.strip())
    except Exception as exc:  # noqa: BLE001
        logger.exception("News parse failed: %s", exc)
        return f"I downloaded news but parsing failed: {exc}"
    if not titles:
        return "I downloaded a news feed but could not parse headlines."
    return "Here are some current headlines:\n" + "\n".join(f"- {t}" for t in titles)


def try_handle(ctx: "CommandContext", text: str) -> Optional["CommandResult"]:
    from girlfriend.commands import girlfriend_emotions
    from girlfriend.core.command_center import CommandResult

    raw = text.strip()
    low = raw.lower()

    m_search = re.match(r"^search google for\s+(.+)$", raw, flags=re.IGNORECASE)
    if m_search:
        query = m_search.group(1).strip()
        url = "https://www.google.com/search?q=" + urllib.parse.quote(query)
        _open_url(url)
        return CommandResult(
            True,
            f"Opened Google results for {query!r}.",
            girlfriend_emotions.EMOTION_HAPPY,
            "web_automation",
        )

    if re.fullmatch(r"open youtube", low):
        _open_url("https://www.youtube.com")
        return CommandResult(
            True,
            "YouTube is opening in your browser.",
            girlfriend_emotions.EMOTION_HAPPY,
            "web_automation",
        )

    m_play = re.match(r"^play\s+(.+)\s+on youtube$", raw, flags=re.IGNORECASE)
    if m_play:
        song = m_play.group(1).strip()
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(song)
        _open_url(url)
        return CommandResult(
            True,
            f"I opened YouTube search for {song!r}.",
            girlfriend_emotions.EMOTION_PLAYFUL,
            "web_automation",
        )

    if "what's the news today" in low or "what is the news today" in low:
        summary = _news_headlines()
        return CommandResult(True, summary, girlfriend_emotions.EMOTION_LISTENING, "web_automation")

    m_weather = re.match(r"^weather in\s+(.+)$", raw, flags=re.IGNORECASE)
    if m_weather:
        city = m_weather.group(1).strip().rstrip(".")
        summary = _weather_summary(city)
        return CommandResult(
            True,
            summary,
            girlfriend_emotions.EMOTION_NEUTRAL,
            "web_automation",
        )

    m_what = re.match(r"^what is\s+(.+)\??$", raw, flags=re.IGNORECASE)
    if m_what:
        topic = m_what.group(1).strip()
        url = "https://www.google.com/search?q=" + urllib.parse.quote(topic)
        _open_url(url)
        return CommandResult(
            True,
            f"I opened a browser search for {topic!r}.",
            girlfriend_emotions.EMOTION_THINKING,
            "web_automation",
        )

    return None
