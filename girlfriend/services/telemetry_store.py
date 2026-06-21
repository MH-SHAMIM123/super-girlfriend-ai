"""Background telemetry sampler with delta-only event publishing."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from typing import TYPE_CHECKING, Optional

import psutil

from girlfriend.core.health_checker import HealthChecker
from girlfriend.domain.telemetry import TelemetrySnapshot
from girlfriend.services.events import TelemetryUpdated

if TYPE_CHECKING:
    from girlfriend.services.control_registry import ControlRegistry
    from girlfriend.services.event_bus import EventBus

logger = logging.getLogger(__name__)

_INITIAL = TelemetrySnapshot(
    api_latency_ms=0.0,
    memory_util_pct=0.0,
    cpu_pct=0.0,
    active_provider="",
    network_bytes_sec=0,
    pipeline_stage="idle",
    version=0,
)


class TelemetryStore:
    """
    Samples host metrics at ~1 Hz; publishes ``TelemetryUpdated`` only when
    snapshot fields change beyond epsilon thresholds.
    """

    def __init__(
        self,
        *,
        event_bus: Optional["EventBus"] = None,
        control: Optional["ControlRegistry"] = None,
        health: Optional[HealthChecker] = None,
        interval_sec: float = 1.0,
    ) -> None:
        self._bus = event_bus
        self._control = control
        self._health = health or HealthChecker()
        self._interval = max(0.25, interval_sec)
        self._lock = threading.Lock()
        self._current = _INITIAL
        self._version = 0
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_net = psutil.net_io_counters()
        self._last_net_ts = time.monotonic()
        self._last_api_latency = 0.0

    @property
    def snapshot(self) -> TelemetrySnapshot:
        with self._lock:
            return self._current

    def set_api_latency_ms(self, latency_ms: float) -> None:
        with self._lock:
            self._last_api_latency = max(0.0, latency_ms)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run_loop, name="TelemetryStore", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _network_bytes_sec(self) -> int:
        now = time.monotonic()
        counters = psutil.net_io_counters()
        elapsed = max(0.001, now - self._last_net_ts)
        if self._last_net is None:
            self._last_net = counters
            self._last_net_ts = now
            return 0
        delta = (counters.bytes_sent + counters.bytes_recv) - (
            self._last_net.bytes_sent + self._last_net.bytes_recv
        )
        self._last_net = counters
        self._last_net_ts = now
        return int(delta / elapsed)

    def _sample(self) -> TelemetrySnapshot:
        proc = self._health.check_process()
        cpu = float(proc.get("cpu_percent", 0.0)) if proc.get("ok") else 0.0
        mem_pct = float(proc.get("memory_percent", 0.0)) if proc.get("ok") else 0.0
        provider = ""
        stage = "idle"
        latency = 0.0
        if self._control is not None:
            provider = self._control.last_provider()
            stage = self._control.pipeline_stage()
        with self._lock:
            latency = self._last_api_latency
        self._version += 1
        return TelemetrySnapshot(
            api_latency_ms=latency,
            memory_util_pct=mem_pct,
            cpu_pct=cpu,
            active_provider=provider,
            network_bytes_sec=self._network_bytes_sec(),
            pipeline_stage=stage,
            version=self._version,
        )

    def _run_loop(self) -> None:
        while not self._stop.is_set():
            try:
                new_snap = self._sample()
                with self._lock:
                    prev = self._current
                    changed = new_snap.delta_fields(prev) if prev.version else tuple(new_snap.__dataclass_fields__)
                    if not changed and prev.version > 0:
                        time.sleep(self._interval)
                        continue
                    self._current = new_snap
                if self._bus is not None and changed:
                    self._bus.publish(TelemetryUpdated(snapshot=new_snap, changed_fields=changed))
            except Exception as exc:  # noqa: BLE001
                logger.debug("Telemetry sample failed: %s", exc)
            time.sleep(self._interval)

    @staticmethod
    def new_turn_id() -> str:
        return uuid.uuid4().hex[:12]
