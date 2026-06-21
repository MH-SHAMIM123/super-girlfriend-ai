"""
Core domain events for pub/sub (transport- and UI-agnostic dataclasses).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from girlfriend.domain.pipeline import PipelineStage
from girlfriend.domain.telemetry import TelemetrySnapshot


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


@dataclass(frozen=True)
class TelemetryUpdated:
    """Published when host telemetry snapshot changes (delta-only)."""

    snapshot: TelemetrySnapshot
    changed_fields: tuple[str, ...]


@dataclass(frozen=True)
class PipelineTraceRecorded:
    """Full orchestration branch trace for one turn."""

    stages: tuple[PipelineStage, ...]
    turn_id: str


@dataclass(frozen=True)
class ModuleStateChanged:
    """Dashboard or message plugin enable/disable."""

    module_id: str
    enabled: bool


@dataclass(frozen=True)
class EventLogEntry:
    """Ring-buffer record of any bus delivery for command hierarchy UI."""

    timestamp: datetime
    event_type: str
    summary: str


@dataclass(frozen=True)
class OrchestrationModeChanged:
    """Autopilot vs manual override."""

    mode: str


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
