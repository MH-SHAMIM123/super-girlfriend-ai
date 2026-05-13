"""
Core domain events for pub/sub (transport- and UI-agnostic dataclasses).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class MessageReceived:
    """User or system message entered the orchestration pipeline."""

    sender: str
    content: str


@dataclass(frozen=True)
class AssistantResponseGenerated:
    """Final assistant text for a turn (after persistence side-effects)."""

    response_text: str
    emotion: str
    source: str = "unknown"
    handled_by_command: bool = False
    router_provider: Optional[str] = None
    router_metadata: Optional[dict[str, Any]] = None


@dataclass(frozen=True)
class CommandExecuted:
    """A structured command or plugin path completed."""

    command_name: str
    status: str


@dataclass(frozen=True)
class EmotionChanged:
    """Avatar / UX emotion state should update."""

    new_emotion: str


@dataclass(frozen=True)
class SystemHealthAlert:
    """Operational or health signal for dashboards or logging."""

    message: str
    severity: str
