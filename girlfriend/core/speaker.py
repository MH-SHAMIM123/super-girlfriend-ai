"""
Non-blocking text-to-speech using a dedicated worker thread and a command queue.
pyttsx3 is initialized and used only on that thread (required on Windows).
"""

from __future__ import annotations

import logging
import queue
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

logger = logging.getLogger(__name__)


@dataclass
class _SpeakJob:
    text: str
    interrupt_prior: bool


class Speaker:
    """
    Thread-safe TTS. Call `speak()` from any thread; audio runs on the worker.
    """

    def __init__(
        self,
        rate: int = 180,
        volume: float = 0.95,
        on_start: Optional[Callable[[str], None]] = None,
        on_done: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._rate = int(rate)
        self._volume = float(max(0.0, min(1.0, volume)))
        self._on_start = on_start
        self._on_done = on_done

        self._q: queue.Queue[Optional[_SpeakJob]] = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._speaking = threading.Event()
        self._current_text = ""
        self._lock = threading.Lock()
        self._engine = None
        self._engine_init_error: Optional[str] = None

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._worker,
                name="SuperGirlfriend-TTS",
                daemon=True,
            )
            self._thread.start()

    def stop(self, drain: bool = False) -> None:
        self._stop.set()
        self._q.put_nowait(None)
        if self._thread:
            self._thread.join(timeout=5.0 if drain else 1.0)
            self._thread = None

    def is_speaking(self) -> bool:
        return self._speaking.is_set()

    def current_utterance(self) -> str:
        return self._current_text

    def speak(self, text: str, *, interrupt: bool = False) -> None:
        cleaned = (text or "").strip()
        if not cleaned:
            return
        self.start()
        self._q.put(_SpeakJob(text=cleaned, interrupt_prior=interrupt))

    def stop_speech(self) -> None:
        while True:
            try:
                self._q.get_nowait()
            except queue.Empty:
                break
        if self._engine is not None:
            try:
                self._engine.stop()
            except Exception as exc:  # noqa: BLE001
                logger.debug("TTS stop: %s", exc)
        self._speaking.clear()
        self._current_text = ""

    def set_rate(self, rate: int) -> None:
        self._rate = int(rate)
        eng = self._engine
        if eng is not None:
            try:
                eng.setProperty("rate", self._rate)
            except Exception as exc:  # noqa: BLE001
                logger.debug("set_rate: %s", exc)

    def set_volume(self, volume: float) -> None:
        self._volume = float(max(0.0, min(1.0, volume)))
        eng = self._engine
        if eng is not None:
            try:
                eng.setProperty("volume", self._volume)
            except Exception as exc:  # noqa: BLE001
                logger.debug("set_volume: %s", exc)

    def _init_engine(self) -> bool:
        if self._engine is not None:
            return True
        try:
            import pyttsx3  # type: ignore import-not-found
        except ImportError as exc:
            self._engine_init_error = f"pyttsx3 not installed: {exc}"
            logger.error(self._engine_init_error)
            return False
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", self._rate)
            engine.setProperty("volume", self._volume)
            self._engine = engine
            self._engine_init_error = None
            return True
        except Exception as exc:  # noqa: BLE001
            self._engine_init_error = f"pyttsx3 init failed: {exc}"
            logger.error(self._engine_init_error)
            self._engine = None
            return False

    def _worker(self) -> None:
        if not self._init_engine():
            self._drain_fallback_loop()
            return

        assert self._engine is not None
        engine = self._engine

        while not self._stop.is_set():
            job = self._q.get()
            if job is None:
                break
            if job.interrupt_prior:
                try:
                    engine.stop()
                except Exception as exc:  # noqa: BLE001
                    logger.debug("engine.stop: %s", exc)
                self._drain_pending_nonblocking()

            utterance = job.text
            self._current_text = utterance
            self._speaking.set()
            if self._on_start:
                try:
                    self._on_start(utterance)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("on_start callback: %s", exc, exc_info=True)

            spoken = False
            try:
                engine.say(utterance)
                engine.runAndWait()
                spoken = True
            except Exception as exc:  # noqa: BLE001
                logger.exception("TTS playback failed: %s", exc)
                self._windows_tone_fallback(utterance)

            self._speaking.clear()
            self._current_text = ""
            if self._on_done:
                try:
                    self._on_done(utterance if spoken else "")
                except Exception as exc:  # noqa: BLE001
                    logger.debug("on_done callback: %s", exc, exc_info=True)

        try:
            engine.stop()
        except Exception as exc:  # noqa: BLE001
            logger.debug("engine shutdown: %s", exc)

    def _drain_pending_nonblocking(self) -> None:
        while True:
            try:
                self._q.get_nowait()
            except queue.Empty:
                break

    def _drain_fallback_loop(self) -> None:
        while not self._stop.is_set():
            job = self._q.get()
            if job is None:
                break
            logger.warning("TTS unavailable (%s); using console fallback", self._engine_init_error)
            self._speaking.set()
            if self._on_start:
                try:
                    self._on_start(job.text)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("on_start fallback: %s", exc)
            sys.stdout.write(f"\n[Super Girlfriend says]: {job.text}\n")
            sys.stdout.flush()
            self._windows_tone_fallback(job.text)
            self._speaking.clear()
            if self._on_done:
                try:
                    self._on_done(job.text)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("on_done fallback: %s", exc)

    def _windows_tone_fallback(self, utterance: str) -> None:
        if sys.platform != "win32":
            time.sleep(min(2.0, max(0.4, len(utterance) / 80.0)))
            return
        try:
            import winsound  # noqa: PLC0415

            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception as exc:  # noqa: BLE001
            logger.debug("winsound fallback: %s", exc)
            time.sleep(min(2.0, max(0.4, len(utterance) / 80.0)))
