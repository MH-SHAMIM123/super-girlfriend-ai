"""Periodic health checks publishing SystemHealthAlert on failure."""

from __future__ import annotations

import logging
import threading
import time
from typing import TYPE_CHECKING, Optional

from girlfriend.core.health_checker import HealthChecker
from girlfriend.services.events import SystemHealthAlert

if TYPE_CHECKING:
    from girlfriend.services.event_bus import EventBus

logger = logging.getLogger(__name__)


class HealthProbe:
    """Background thread running aggregated health checks."""

    def __init__(
        self,
        *,
        event_bus: Optional["EventBus"] = None,
        health: Optional[HealthChecker] = None,
        interval_sec: float = 30.0,
    ) -> None:
        self._bus = event_bus
        self._health = health or HealthChecker()
        self._interval = max(5.0, interval_sec)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="HealthProbe", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                report = self._health.run_lightweight_checks()
                for key, val in report.items():
                    if isinstance(val, dict) and val.get("ok") is False:
                        detail = val.get("detail", str(val))
                        if self._bus:
                            self._bus.publish(
                                SystemHealthAlert(
                                    message=f"{key}: {detail}",
                                    severity="warning",
                                )
                            )
            except Exception as exc:  # noqa: BLE001
                logger.debug("Health probe failed: %s", exc)
            time.sleep(self._interval)
