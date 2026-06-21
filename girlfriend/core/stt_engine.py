"""
Speech-to-text engine discovery, fallback chain, and transcription.

Resolves a priority-ordered engine chain at startup and degrades gracefully
when cloud STT (Google) is unreachable — common on offline or DNS-blocked hosts.
"""

from __future__ import annotations

import importlib.util
import logging
import os
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

_LOG_COOLDOWN_SEC = 30.0


class STTEngine(str, Enum):
    AUTO = "auto"
    GOOGLE = "google"
    WHISPER = "whisper"
    VOSK = "vosk"
    SPHINX = "sphinx"


def _module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _default_vosk_model_paths() -> list[Path]:
    from girlfriend.utils.helpers import package_data_dir

    data = package_data_dir()
    return [
        Path(os.environ.get("VOSK_MODEL_PATH", "")),
        data / "vosk-model",
        data / "vosk-model-small-en-us-0.15",
        Path.home() / ".cache" / "super-girlfriend" / "vosk-model-small-en-us-0.15",
    ]


def resolve_vosk_model_path(explicit: Optional[str] = None) -> Optional[Path]:
    """Return the first existing Vosk model directory, if any."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    candidates.extend(_default_vosk_model_paths())
    for path in candidates:
        if path and path.is_dir() and (path / "am").exists():
            return path
    return None


@dataclass
class STTProbeResult:
    engine: STTEngine
    available: bool
    detail: str = ""


def probe_engines(*, vosk_model_path: Optional[str] = None) -> list[STTProbeResult]:
    """Check which STT backends are importable / configured."""
    results: list[STTProbeResult] = []

    results.append(
        STTProbeResult(
            STTEngine.GOOGLE,
            True,
            "Requires network; used when online.",
        )
    )

    whisper_ok = _module_available("whisper")
    results.append(
        STTProbeResult(
            STTEngine.WHISPER,
            whisper_ok,
            "Install openai-whisper for offline STT." if not whisper_ok else "Ready.",
        )
    )

    vosk_ok = _module_available("vosk")
    model = resolve_vosk_model_path(vosk_model_path) if vosk_ok else None
    if vosk_ok and model:
        vosk_detail = f"Model at {model}"
        vosk_ready = True
    elif vosk_ok:
        vosk_detail = (
            "Vosk installed but no model found. Set VOSK_MODEL_PATH or place a "
            "model under girlfriend/data/vosk-model."
        )
        vosk_ready = False
    else:
        vosk_detail = "Install vosk and download a language model for offline STT."
        vosk_ready = False
    results.append(STTProbeResult(STTEngine.VOSK, vosk_ready, vosk_detail))

    sphinx_ok = _module_available("pocketsphinx")
    results.append(
        STTProbeResult(
            STTEngine.SPHINX,
            sphinx_ok,
            "Install PocketSphinx for legacy offline STT." if not sphinx_ok else "Ready.",
        )
    )
    return results


def build_engine_chain(
    preference: str | STTEngine,
    *,
    vosk_model_path: Optional[str] = None,
    language: str = "en-US",
) -> list[STTEngine]:
    """
    Build an ordered STT fallback chain from user preference and availability.

    ``auto`` prefers offline engines when installed, then Google for accuracy.
    For Bangla (`bn-*`), Google/Whisper are preferred over English-only Vosk.
    """
    pref = STTEngine(preference) if isinstance(preference, str) else preference
    probes = {p.engine: p for p in probe_engines(vosk_model_path=vosk_model_path)}
    is_bangla = language.lower().startswith("bn")

    def _ready(engine: STTEngine) -> bool:
        if engine == STTEngine.GOOGLE:
            return True
        return probes.get(engine, STTProbeResult(engine, False)).available

    if pref != STTEngine.AUTO:
        chain = [pref]
        fallbacks = (
            (STTEngine.GOOGLE, STTEngine.WHISPER, STTEngine.VOSK, STTEngine.SPHINX)
            if is_bangla
            else (STTEngine.VOSK, STTEngine.WHISPER, STTEngine.SPHINX, STTEngine.GOOGLE)
        )
        for fallback in fallbacks:
            if fallback != pref and _ready(fallback) and fallback not in chain:
                chain.append(fallback)
        return chain

    if is_bangla:
        order = (STTEngine.GOOGLE, STTEngine.WHISPER, STTEngine.VOSK, STTEngine.SPHINX)
    else:
        order = (STTEngine.VOSK, STTEngine.WHISPER, STTEngine.SPHINX, STTEngine.GOOGLE)

    chain: list[STTEngine] = []
    for engine in order:
        if _ready(engine) and engine not in chain:
            chain.append(engine)
    return chain or [STTEngine.GOOGLE]


@dataclass
class STTTranscriber:
    """Stateful transcriber with session-level engine failover and rate-limited logs."""

    language: str = "en-US"
    engine_preference: str = "auto"
    vosk_model_path: Optional[str] = None
    _chain: list[STTEngine] = field(default_factory=list)
    _disabled: set[STTEngine] = field(default_factory=set)
    _last_log_at: dict[str, float] = field(default_factory=dict)
    _vosk_model: Any = None

    def __post_init__(self) -> None:
        self._chain = build_engine_chain(
            self.engine_preference,
            vosk_model_path=self.vosk_model_path,
            language=self.language,
        )
        logger.info(
            "STT engine chain: %s",
            " -> ".join(e.value for e in self._chain),
        )

    @property
    def active_chain(self) -> list[STTEngine]:
        return [e for e in self._chain if e not in self._disabled]

    def status(self) -> dict[str, Any]:
        return {
            "preference": self.engine_preference,
            "chain": [e.value for e in self._chain],
            "active": [e.value for e in self.active_chain],
            "disabled": [e.value for e in self._disabled],
            "probes": [
                {"engine": p.engine.value, "available": p.available, "detail": p.detail}
                for p in probe_engines(vosk_model_path=self.vosk_model_path)
            ],
        }

    def _log_throttled(self, key: str, level: int, msg: str, *args: Any) -> None:
        now = time.monotonic()
        last = self._last_log_at.get(key, 0.0)
        if now - last < _LOG_COOLDOWN_SEC:
            return
        self._last_log_at[key] = now
        logger.log(level, msg, *args)

    def _disable_engine(self, engine: STTEngine, reason: str) -> None:
        if engine in self._disabled:
            return
        self._disabled.add(engine)
        self._log_throttled(
            f"disable-{engine.value}",
            logging.WARNING,
            "Disabling STT engine %s for this session: %s",
            engine.value,
            reason,
        )

    def transcribe(self, recognizer: Any, audio: Any) -> str:
        import speech_recognition as sr  # type: ignore import-not-found

        chain = self.active_chain
        if not chain:
            self._log_throttled(
                "no-engines",
                logging.ERROR,
                "No STT engines available. Install offline deps: pip install -r requirements-voice-offline.txt",
            )
            return ""

        last_error: Optional[Exception] = None
        for engine in chain:
            try:
                text = self._transcribe_with(recognizer, audio, engine)
                if text:
                    return text
                return ""
            except sr.UnknownValueError:
                return ""
            except sr.RequestError as exc:
                last_error = exc
                self._disable_engine(engine, str(exc))
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                self._log_throttled(
                    f"fail-{engine.value}",
                    logging.DEBUG,
                    "STT engine %s failed: %s",
                    engine.value,
                    exc,
                )

        if last_error is not None:
            self._log_throttled(
                "all-failed",
                logging.WARNING,
                "All STT engines failed (last: %s). Speech input paused until engines recover.",
                last_error,
            )
        return ""

    def _transcribe_with(self, recognizer: Any, audio: Any, engine: STTEngine) -> str:
        import speech_recognition as sr  # type: ignore import-not-found

        if engine == STTEngine.GOOGLE:
            return recognizer.recognize_google(audio, language=self.language)

        if engine == STTEngine.WHISPER:
            whisper_fn = getattr(recognizer, "recognize_whisper", None)
            if not callable(whisper_fn):
                raise sr.RequestError("Whisper backend not available.")
            lang = self.language[:2] if len(self.language) >= 2 else "en"
            return whisper_fn(audio, language=lang)

        if engine == STTEngine.VOSK:
            if not _module_available("vosk"):
                raise sr.RequestError("Vosk not installed.")
            model_path = resolve_vosk_model_path(self.vosk_model_path)
            if model_path is None:
                raise sr.RequestError("Vosk model directory not found.")
            vosk_fn = getattr(recognizer, "recognize_vosk", None)
            if not callable(vosk_fn):
                raise sr.RequestError("recognize_vosk not available in speech_recognition.")
            return vosk_fn(audio)

        if engine == STTEngine.SPHINX:
            return recognizer.recognize_sphinx(audio)

        raise sr.RequestError(f"Unsupported STT engine: {engine}")
