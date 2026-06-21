"""
Example weather plugin using the public Open-Meteo API (no API key).
"""

from __future__ import annotations

import logging
import re
from typing import Optional, Tuple

import requests

from girlfriend.plugins.plugin_manager import PluginContext
from girlfriend.services.module_registry import ModuleRegistry

logger = logging.getLogger(__name__)

PRIORITY = 15


def _geocode(name: str) -> Optional[tuple[float, float]]:
    try:
        resp = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": name, "count": 1},
            timeout=12,
        )
        resp.raise_for_status()
        data = resp.json()
        rows = data.get("results") or []
        if not rows:
            return None
        return float(rows[0]["latitude"]), float(rows[0]["longitude"])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Weather geocode failed: %s", exc)
        return None


def _forecast(lat: float, lon: float) -> str:
    resp = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
            "timezone": "auto",
        },
        timeout=12,
    )
    resp.raise_for_status()
    cur = resp.json().get("current", {})
    return (
        f"Temperature {cur.get('temperature_2m')}°C, "
        f"humidity {cur.get('relative_humidity_2m')}%, "
        f"wind {cur.get('wind_speed_10m')} m/s."
    )


def handle_weather(_ctx: PluginContext, text: str) -> Optional[Tuple[str, str]]:
    m = re.match(r"^weather in\s+(.+)$", text.strip(), flags=re.IGNORECASE)
    if not m:
        return None
    city = m.group(1).strip().rstrip(".")
    coords = _geocode(city)
    if not coords:
        return f"I could not resolve coordinates for {city!r}.", "thinking"
    try:
        body = _forecast(coords[0], coords[1])
    except Exception as exc:  # noqa: BLE001
        return f"Weather service error: {exc}", "sad"
    return f"{city}: {body}", "happy"


def register(registry: ModuleRegistry) -> None:
    registry.register_message_handler("weather", PRIORITY, handle_weather)
