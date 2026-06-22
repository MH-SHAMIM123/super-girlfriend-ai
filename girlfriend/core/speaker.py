"""
Non-blocking text-to-speech using a dedicated worker thread and a command queue.
pyttsx3 is initialized and used only on that thread (required on Windows).
"""

from __future__ import annotations

import logging
import math
import queue
import random
import sys
import threading
import time
from dataclasses import dataclass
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
        self._output_level = 0.0
        self._level_lock = threading.Lock()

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

    def output_level(self) -> float:
        """Thread-safe normalized TTS output level in ``0.0``..``1.0``."""
        with self._level_lock:
            return self._output_level

    def _set_output_level(self, level: float) -> None:
        with self._level_lock:
            self._output_level = max(0.0, min(1.0, float(level)))

    def speak(self, text: str, *, interrupt: bool = False) -> None:
        cleaned = (text or "").strip()
        if not cleaned:
            return
        self.start()
        self._q.put(_SpeakJob(text=cleaned, interrupt_prior=interrupt))

    def stop_speech(self) -> None:
        was_speaking = self._speaking.is_set()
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
        self._set_output_level(0.0)
        if was_speaking and self._on_done:
            try:
                self._on_done("")
            except Exception as exc:  # noqa: BLE001
                logger.debug("on_done interrupt: %s", exc)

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
            level_stop = threading.Event()
            level_thread = threading.Thread(
                target=self._level_loop,
                args=(utterance, level_stop),
                name="SuperGirlfriend-TTS-Level",
                daemon=True,
            )
            level_thread.start()
            try:
                engine.say(utterance)
                engine.runAndWait()
                spoken = True
            except Exception as exc:  # noqa: BLE001
                logger.exception("TTS playback failed: %s", exc)
                self._windows_tone_fallback(utterance)
            finally:
                level_stop.set()
                level_thread.join(timeout=0.5)
                self._set_output_level(0.0)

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
            level_stop = threading.Event()
            level_thread = threading.Thread(
                target=self._level_loop,
                args=(job.text, level_stop),
                name="SuperGirlfriend-TTS-Level",
                daemon=True,
            )
            level_thread.start()
            try:
                sys.stdout.write(f"\n[Super Girlfriend says]: {job.text}\n")
                sys.stdout.flush()
                self._windows_tone_fallback(job.text)
            finally:
                level_stop.set()
                level_thread.join(timeout=0.5)
                self._set_output_level(0.0)
            self._speaking.clear()
            if self._on_done:
                try:
                    self._on_done(job.text)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("on_done fallback: %s", exc)

    def _level_loop(self, utterance: str, stop: threading.Event) -> None:
        """Emit syllable-shaped levels while TTS audio is playing."""
        seed = hash(utterance) & 0xFFFF
        start = time.monotonic()
        chars_per_sec = max(6.0, self._rate / 11.0)
        duration_est = max(0.8, len(utterance) / chars_per_sec)
        while not stop.is_set() and self._speaking.is_set():
            elapsed = time.monotonic() - start
            progress = min(1.0, elapsed / duration_est)
            syllable_a = abs(math.sin(elapsed * 8.2 + seed * 0.017)) ** 0.55
            syllable_b = abs(math.sin(elapsed * 12.7 + seed * 0.031)) ** 0.75
            micro = random.uniform(0.82, 1.0)
            level = self._volume * (0.18 + 0.52 * syllable_a + 0.22 * syllable_b) * micro
            if progress > 0.92:
                level *= max(0.0, (1.0 - progress) / 0.08)
            self._set_output_level(level)
            time.sleep(1.0 / 60.0)
        self._set_output_level(0.0)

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
