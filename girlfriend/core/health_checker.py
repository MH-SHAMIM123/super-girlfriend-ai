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
from typing import Any, Optional, TYPE_CHECKING

import psutil
from sqlalchemy.exc import SQLAlchemyError

from girlfriend.core.memory_system import MemorySystem

if TYPE_CHECKING:
    from girlfriend.ai_models.model_router import ModelRouter
    from girlfriend.core.vector_memory import VectorMemory

logger = logging.getLogger(__name__)


@dataclass
class HealthChecker:
    """Aggregates quick health probes suitable for UI badges or watchdogs."""

    memory: MemorySystem = field(default_factory=MemorySystem)
    vector: Optional["VectorMemory"] = field(default=None, repr=False)
    _router: Optional["ModelRouter"] = field(default=None, repr=False)

    def attach_router(self, router: "ModelRouter") -> None:
        self._router = router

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

    def check_process(self, *, interval: float | None = None) -> dict[str, Any]:
        try:
            cpu = psutil.cpu_percent(interval=interval)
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

    def check_vector_memory(self) -> dict[str, Any]:
        if self.vector is None:
            return {"ok": False, "enabled": False, "detail": "not wired"}
        return self.vector.healthcheck()

    def run_lightweight_checks(self) -> dict[str, Any]:
        """Fast periodic checks — no mic open, no live LLM API calls."""
        return {
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "database": self.check_database(),
            "vector_memory": self.check_vector_memory(),
            "disk": self.check_disk(),
            "process": self.check_process(interval=None),
            "temp": self.check_temp_writable(),
            "llm_providers": self.check_llm_providers(deep=False),
        }

    def run_all_checks(self) -> dict[str, Any]:
        return {
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "microphone": self.check_microphone(),
            "stt": self.check_stt_engines(),
            "llm_providers": self.check_llm_providers(deep=True),
            "database": self.check_database(),
            "vector_memory": self.check_vector_memory(),
            "disk": self.check_disk(),
            "process": self.check_process(interval=0.2),
            "temp": self.check_temp_writable(),
            "optional_imports": self.check_optional_imports(),
        }

    def check_llm_providers(self, *, deep: bool = False) -> dict[str, Any]:
        try:
            router = self._router
            if router is None:
                from girlfriend.ai_models.model_router import ModelRouter

                router = ModelRouter()
            probes = router.probe_providers(deep=deep)
            any_ok = any(bool(v.get("ok")) for v in probes.values() if isinstance(v, dict))
            configured = any(
                bool(v.get("configured"))
                for v in probes.values()
                if isinstance(v, dict) and "configured" in v
            )
            return {"ok": any_ok or configured, "providers": probes, "deep": deep}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def summary_line(self) -> str:
        report = self.run_all_checks()
        mic = "ok" if report["microphone"].get("ok") else "issue"
        db = "ok" if report["database"].get("ok") else "issue"
        cpu = report["process"].get("cpu_percent")
        return f"Health: mic={mic}, db={db}, cpu={cpu}%"
