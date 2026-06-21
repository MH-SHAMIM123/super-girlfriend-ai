"""Design tokens for the premium holographic HUD (reference palette)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HolographicTokens:
    bg_deep: str = "#05070D"
    bg_mid: str = "#0A0E18"
    primary: str = "#00F5FF"
    secondary: str = "#B026FF"
    accent: str = "#FF4FD8"
    success: str = "#00FF41"
    danger: str = "#FF3366"
    text_primary: str = "#E8EAEF"
    text_muted: str = "#7A8499"
    glass_fill: str = "rgba(255,255,255,0.04)"
    glass_border: str = "rgba(0,245,255,0.2)"
    radius_md: int = 12
    space_xs: int = 8
    space_sm: int = 16
    space_md: int = 24
    space_lg: int = 32
    font_heading: str = "Orbitron"
    font_body: str = "Inter"


HOLO = HolographicTokens()
