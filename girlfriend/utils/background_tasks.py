"""Qt-friendly background execution using the global thread pool."""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

logger = logging.getLogger(__name__)


class _Runnable(QRunnable):
    def __init__(
        self,
        fn: Callable[..., Any],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
        signals: "TaskSignals",
    ) -> None:
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self._signals = signals

    def run(self) -> None:
        try:
            result = self._fn(*self._args, **self._kwargs)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Background task failed: %s", exc)
            self._signals.failed.emit(str(exc))
        else:
            self._signals.finished.emit(result)


class TaskSignals(QObject):
    """Cross-thread delivery of task results (queued to the receiver's thread)."""

    finished = pyqtSignal(object)
    failed = pyqtSignal(str)


class BackgroundTaskRunner(QObject):
    """Schedules callables on ``QThreadPool.globalInstance()``."""

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool.globalInstance()
        self.signals = TaskSignals(self)

    def run(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        runnable = _Runnable(fn, args, kwargs, self.signals)
        self._pool.start(runnable)
