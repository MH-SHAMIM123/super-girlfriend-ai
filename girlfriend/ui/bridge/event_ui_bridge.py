"""Marshals EventBus deliveries onto the Qt GUI thread via signals."""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal


class EventUiBridge(QObject):
    """Thread-safe bridge from worker threads to Qt slots."""

    assistant_response = pyqtSignal(object)
    emotion_changed = pyqtSignal(str)
    telemetry_updated = pyqtSignal(object)
    health_alert = pyqtSignal(object)
    command_executed = pyqtSignal(object)
    pipeline_trace = pyqtSignal(object)
    module_state_changed = pyqtSignal(object)
    event_logged = pyqtSignal(object)
    mode_changed = pyqtSignal(str)
