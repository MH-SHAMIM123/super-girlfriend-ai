"""
Host diagnostics: CPU, memory, disk, microphone availability, database health.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import psutil
from sqlalchemy.exc import SQLAlchemyError

from girlfriend.core.memory_system import MemorySystem

logger = logging.getLogger(__name__)


@dataclass
class HealthChecker:
    """Aggregates quick health probes suitable for UI badges or watchdogs."""

    memory: MemorySystem = field(default_factory=MemorySystem)

    def check_microphone(self) -> dict[str, Any]:
        try:
            import speech_recognition as sr  # type: ignore import-not-found

            try:
                microphone = sr.Microphone()
            except (OSError, AttributeError):
                from girlfriend.core.sounddevice_microphone import SoundDeviceMicrophone
                microphone = SoundDeviceMicrophone()

            with microphone:
                recognizer = sr.Recognizer()
                recognizer.adjust_for_ambient_noise(microphone, duration=0.2)
        except OSError as exc:
            return {"ok": False, "detail": str(exc)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "detail": str(exc)}
        return {"ok": True, "detail": "Microphone opened successfully."}

    def check_database(self) -> dict[str, Any]:
        try:
            report = self.memory.healthcheck()
        except (SQLAlchemyError, OSError) as exc:
            return {"ok": False, "detail": str(exc)}
        return report

    def check_disk(self, path: Optional[Path] = None) -> dict[str, Any]:
        target = path or self.memory.db_path.parent
        usage = shutil.disk_usage(str(target))
        free_gb = round(usage.free / (1024**3), 2)
        total_gb = round(usage.total / (1024**3), 2)
        return {
            "ok": free_gb > 0.25,
            "free_gb": free_gb,
            "total_gb": total_gb,
            "path": str(target),
        }

    def check_process(self) -> dict[str, Any]:
        try:
            cpu = psutil.cpu_percent(interval=0.2)
            vm = psutil.virtual_memory()
            return {
                "ok": True,
                "cpu_percent": cpu,
                "memory_percent": vm.percent,
                "memory_available_gb": round(vm.available / (1024**3), 2),
            }
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "detail": str(exc)}

    def check_temp_writable(self) -> dict[str, Any]:
        try:
            fd, name = tempfile.mkstemp(prefix="sgf_health_", text=True)
            os.close(fd)
            Path(name).unlink(missing_ok=True)
        except OSError as exc:
            return {"ok": False, "detail": str(exc)}
        return {"ok": True, "detail": "Temporary directory writable."}

    def check_stt_engines(self) -> dict[str, Any]:
        from girlfriend.core.stt_engine import probe_engines

        probes = probe_engines()
        offline_ready = any(
            p.available for p in probes if p.engine.value in {"vosk", "whisper", "sphinx"}
        )
        return {
            "ok": offline_ready or True,
            "offline_ready": offline_ready,
            "engines": [
                {"engine": p.engine.value, "available": p.available, "detail": p.detail}
                for p in probes
            ],
        }

    def check_optional_imports(self) -> dict[str, Any]:
        import importlib

        modules = [
            "PyQt6",
            "google.generativeai",
            "openai",
            "anthropic",
            "chromadb",
            "pyttsx3",
            "pyautogui",
            "pyqtgraph",
            "vosk",
        ]
        results: dict[str, bool] = {}
        for name in modules:
            try:
                importlib.import_module(name)
                results[name] = True
            except Exception:  # noqa: BLE001
                results[name] = False
        return {"ok": True, "modules": results}

    def run_all_checks(self) -> dict[str, Any]:
        return {
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "microphone": self.check_microphone(),
            "stt": self.check_stt_engines(),
            "database": self.check_database(),
            "disk": self.check_disk(),
            "process": self.check_process(),
            "temp": self.check_temp_writable(),
            "optional_imports": self.check_optional_imports(),
        }

    def summary_line(self) -> str:
        report = self.run_all_checks()
        mic = "ok" if report["microphone"].get("ok") else "issue"
        db = "ok" if report["database"].get("ok") else "issue"
        cpu = report["process"].get("cpu_percent")
        return f"Health: mic={mic}, db={db}, cpu={cpu}%"
