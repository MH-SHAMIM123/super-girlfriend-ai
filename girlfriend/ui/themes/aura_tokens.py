"""Design tokens for the AURA OS Intelligence dashboard."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AuraTokens:
    bg_deep: str = "#05070A"
    bg_mid: str = "#0A0E18"
    bg_panel: str = "rgba(255,255,255,0.04)"
    primary: str = "#00D2FF"
    secondary: str = "#BD00FF"
    accent: str = "#FF4FD8"
    success: str = "#00FF85"
    warning: str = "#FF9500"
    danger: str = "#FF3366"
    text_primary: str = "#E8EAEF"
    text_muted: str = "#8A94A8"
    glass_fill: str = "rgba(255,255,255,0.04)"
    glass_border: str = "rgba(0,242,255,0.20)"
    glow_cyan: str = "0 0 15px rgba(0,242,255,0.40)"
    radius_md: int = 14
    space_xs: int = 8
    space_sm: int = 12
    space_md: int = 16
    space_lg: int = 24
    font_heading: str = "Inter"
    font_body: str = "Inter"
    sidebar_w: int = 240
    topbar_h: int = 72
    command_deck_h: int = 80
    bottom_row_h: int = 200
    metric_cpu: str = "#00D2FF"
    metric_ram: str = "#BD00FF"
    metric_gpu: str = "#00FF85"
    metric_disk: str = "#FF9500"


AURA = AuraTokens()
