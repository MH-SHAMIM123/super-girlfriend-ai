"""Runtime mode and layout breakpoint enums."""

from __future__ import annotations

from enum import Enum


class OrchestrationMode(str, Enum):
    """Autopilot runs full pipeline; manual blocks LLM fallback."""

    AUTOPILOT = "autopilot"
    MANUAL = "manual"


class Breakpoint(str, Enum):
    """Responsive dashboard layout tiers."""

    WIDE = "wide"
    MEDIUM = "medium"
    NARROW = "narrow"


def breakpoint_for_width(width: int) -> Breakpoint:
    if width >= 1400:
        return Breakpoint.WIDE
    if width >= 1024:
        return Breakpoint.MEDIUM
    return Breakpoint.NARROW
