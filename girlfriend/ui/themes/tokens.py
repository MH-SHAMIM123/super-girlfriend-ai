"""Design tokens for Cyberpunk-Glass theme."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeTokens:
    theme_id: str
    bg_deep: str = "#0a0a0f"
    bg_mid: str = "#121218"
    glass_fill: str = "rgba(18, 22, 32, 0.55)"
    glass_border: str = "rgba(255, 255, 255, 0.08)"
    accent_cyan: str = "#00e5ff"
    accent_magenta: str = "#ff2d95"
    text_primary: str = "#e8eaef"
    text_muted: str = "#7a8499"
    radius_lg: str = "22px"
    font_ui: str = '"Segoe UI", "Inter", sans-serif'
