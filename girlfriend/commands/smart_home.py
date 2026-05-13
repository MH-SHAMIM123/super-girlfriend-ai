"""
Smart-home integrations via configurable HTTP webhooks and JSON payloads.
"""

from __future__ import annotations

import json
import logging
import re
from typing import TYPE_CHECKING, Any, Optional

import requests

if TYPE_CHECKING:
    from girlfriend.core.command_center import CommandContext, CommandResult

logger = logging.getLogger(__name__)


def _load_webhook_url(ctx: "CommandContext") -> Optional[str]:
    from girlfriend.core.security import SecurityManager

    direct = (SecurityManager.get_optional_secret("SMART_HOME_WEBHOOK_URL") or "").strip()
    if direct:
        return direct
    settings_path = ctx.data_dir / "settings.json"
    if not settings_path.exists():
        return None
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        logger.error("settings.json invalid: %s", exc)
        return None
    url = str(data.get("smart_home_webhook_url", "")).strip()
    return url or None


def _post_scene(url: str, scene: str, extra: Optional[dict[str, Any]] = None) -> str:
    payload: dict[str, Any] = {"scene": scene, "source": "super_girlfriend"}
    if extra:
        payload.update(extra)
    try:
        resp = requests.post(url, json=payload, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"Webhook request failed: {exc}") from exc
    body = (resp.text or "").strip()
    if len(body) > 400:
        body = body[:397] + "..."
    if body:
        return f"Home hub responded HTTP {resp.status_code}: {body}"
    return f"Home hub acknowledged HTTP {resp.status_code}."


def try_handle(ctx: "CommandContext", text: str) -> Optional["CommandResult"]:
    from girlfriend.commands import girlfriend_emotions
    from girlfriend.core.command_center import CommandResult

    raw = text.strip()
    low = raw.lower()

    scene: Optional[str] = None
    if "turn on the lights" in low:
        scene = "lights_on"
    elif "turn off the lights" in low:
        scene = "lights_off"
    elif low.startswith("smart home"):
        m_scene = re.match(r"^smart home\s+(.+)$", raw, flags=re.IGNORECASE)
        scene = (m_scene.group(1).strip() if m_scene else "default").strip() or "default"

    if scene is None:
        return None

    url = _load_webhook_url(ctx)
    if not url:
        return CommandResult(
            True,
            "Set SMART_HOME_WEBHOOK_URL in your environment or smart_home_webhook_url "
            "inside girlfriend/data/settings.json to enable automations.",
            girlfriend_emotions.EMOTION_THINKING,
            "smart_home",
        )

    try:
        detail = _post_scene(url, scene)
    except RuntimeError as exc:
        return CommandResult(
            True,
            str(exc),
            girlfriend_emotions.EMOTION_SAD,
            "smart_home",
        )

    return CommandResult(
        True,
        f"Triggered smart home scene {scene!r}. {detail}",
        girlfriend_emotions.EMOTION_HAPPY,
        "smart_home",
    )
