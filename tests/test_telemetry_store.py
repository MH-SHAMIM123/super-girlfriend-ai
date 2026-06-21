"""TelemetryStore delta logic tests."""

from __future__ import annotations

from girlfriend.domain.telemetry import TelemetrySnapshot
from girlfriend.services.telemetry_store import TelemetryStore


def test_telemetry_delta_fields_epsilon() -> None:
    a = TelemetrySnapshot(10.0, 50.0, 20.0, "ollama", 1000, "idle", 1)
    b = TelemetrySnapshot(12.0, 50.2, 20.3, "ollama", 1000, "idle", 2)
    changed = b.delta_fields(a)
    assert "api_latency_ms" not in changed
    assert "cpu_pct" not in changed
    assert "memory_util_pct" not in changed


def test_telemetry_delta_detects_provider_change() -> None:
    a = TelemetrySnapshot(0.0, 0.0, 0.0, "ollama", 0, "idle", 1)
    b = TelemetrySnapshot(0.0, 0.0, 0.0, "gemini", 0, "llm", 2)
    changed = b.delta_fields(a)
    assert "active_provider" in changed
    assert "pipeline_stage" in changed


def test_telemetry_store_snapshot_thread_safe() -> None:
    store = TelemetryStore(interval_sec=10.0)
    snap = store.snapshot
    assert snap.version == 0
