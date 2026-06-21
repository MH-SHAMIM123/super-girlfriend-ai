"""Telemetry snapshot DTO for delta-updated dashboard widgets."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TelemetrySnapshot:
    """Immutable host telemetry sample; version monotonically increases."""

    api_latency_ms: float
    memory_util_pct: float
    cpu_pct: float
    active_provider: str
    network_bytes_sec: int
    pipeline_stage: str
    version: int

    def delta_fields(self, other: "TelemetrySnapshot") -> tuple[str, ...]:
        """Return field names that differ beyond telemetry epsilon."""
        changed: list[str] = []
        if abs(self.api_latency_ms - other.api_latency_ms) > 5.0:
            changed.append("api_latency_ms")
        if abs(self.memory_util_pct - other.memory_util_pct) > 0.5:
            changed.append("memory_util_pct")
        if abs(self.cpu_pct - other.cpu_pct) > 0.5:
            changed.append("cpu_pct")
        if self.active_provider != other.active_provider:
            changed.append("active_provider")
        if self.network_bytes_sec != other.network_bytes_sec:
            changed.append("network_bytes_sec")
        if self.pipeline_stage != other.pipeline_stage:
            changed.append("pipeline_stage")
        return tuple(changed)
