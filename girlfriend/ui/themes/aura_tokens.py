"""Design tokens for the AURA OS Intelligence dashboard (reference palette)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AuraTokens:
    bg_deep: str = "#0a0f1f"
    bg_mid: str = "#101828"
    bg_panel: str = "rgba(20, 20, 30, 0.3)"
    primary: str = "#00ffff"
    secondary: str = "#a020f0"
    accent: str = "#ccff00"
    success: str = "#ccff00"
    warning: str = "#FF9500"
    danger: str = "#FF3366"
    text_primary: str = "#e0e0e0"
    text_muted: str = "#9aa8c4"
    glass_fill: str = "rgba(20, 20, 30, 0.3)"
    glass_border: str = "rgba(0, 255, 255, 0.45)"
    glow_cyan: str = "0 0 22px rgba(0, 255, 255, 0.55)"
    ambient_overlay: str = "rgba(0, 255, 255, 0.08)"
    radius_md: int = 14
    space_xs: int = 8
    space_sm: int = 12
    space_md: int = 16
    space_lg: int = 24
    space_xl: int = 20
    font_heading: str = "Orbitron"
    font_body: str = "Poppins"
    sidebar_w: int = 240
    topbar_h: int = 72
    command_deck_h: int = 80
    bottom_row_h: int = 200
    metric_cpu: str = "#00ffff"
    metric_ram: str = "#a020f0"
    metric_gpu: str = "#00ffff"
    metric_disk: str = "#a020f0"
    glow_intensity: float = 1.44
    avatar_glow_opacity: float = 0.6
    glass_blur_radius: int = 12
    action_browser: str = "#00A3FF"
    action_files: str = "#FF8A00"
    action_cleanup: str = "#00FF47"
    action_apps: str = "#00A3FF"
    action_voice: str = "#7000FF"
    action_screenshot: str = "#FF4D9E"
    contrast_boost: float = 1.15


AURA = AuraTokens()
