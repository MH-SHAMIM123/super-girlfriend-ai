"""Bangla-capable TTS via Microsoft Edge neural voices."""

from __future__ import annotations

import asyncio
import logging
import math
import queue
import random
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)


@dataclass
class _SpeakJob:
    text: str
    interrupt_prior: bool


class EdgeSpeaker:
    """Thread-safe Edge TTS playback with output_level for waveform visualizers."""

    def __init__(
        self,
        voice: str = "bn-BD-NabanitaNeural",
        rate: str = "+0%",
        volume: float = 0.95,
        on_start: Optional[Callable[[str], None]] = None,
        on_done: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._voice = voice
        self._rate = rate
        self._volume = float(max(0.0, min(1.0, volume)))
        self._on_start = on_start
        self._on_done = on_done
        self._q: queue.Queue[Optional[_SpeakJob]] = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._speaking = threading.Event()
        self._current_text = ""
        self._output_level = 0.0
        self._level_lock = threading.Lock()
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._worker,
                name="SuperGirlfriend-EdgeTTS",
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
        self._speaking.clear()
        self._current_text = ""
        self._set_output_level(0.0)
        try:
            import pygame

            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
        except Exception:
            pass
        if was_speaking and self._on_done:
            try:
                self._on_done("")
            except Exception as exc:  # noqa: BLE001
                logger.debug("on_done interrupt: %s", exc)

    def _level_loop(self, duration: float, stop: threading.Event) -> None:
        start = time.monotonic()
        while not stop.is_set() and self._speaking.is_set():
            elapsed = time.monotonic() - start
            if duration > 0 and elapsed >= duration:
                break
            t = elapsed
            level = self._volume * (
                0.2 + 0.45 * abs(math.sin(t * 8.5)) ** 0.6 + 0.25 * abs(math.sin(t * 12.0)) ** 0.8
            ) * random.uniform(0.85, 1.0)
            self._set_output_level(level)
            time.sleep(1.0 / 60.0)
        self._set_output_level(0.0)

    def _play_file(self, path: Path) -> float:
        try:
            import pygame
        except ImportError as exc:
            logger.error("pygame required for Edge TTS playback: %s", exc)
            return 0.5
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        pygame.mixer.music.load(str(path))
        pygame.mixer.music.set_volume(self._volume)
        pygame.mixer.music.play()
        duration = 0.5
        while pygame.mixer.music.get_busy() and not self._stop.is_set():
            time.sleep(0.05)
            duration += 0.05
        return min(duration, 120.0)

    async def _synthesize(self, text: str, out_path: Path) -> None:
        import edge_tts

        communicate = edge_tts.Communicate(text, self._voice, rate=self._rate)
        await communicate.save(str(out_path))

    def _synthesize_sync(self, text: str, out_path: Path) -> None:
        asyncio.run(self._synthesize(text, out_path))

    def _worker(self) -> None:
        try:
            import edge_tts  # noqa: F401
        except ImportError:
            logger.error("edge-tts not installed; pip install edge-tts")
            self._drain_fallback()
            return

        while not self._stop.is_set():
            job = self._q.get()
            if job is None:
                break
            if job.interrupt_prior:
                self.stop_speech()

            utterance = job.text
            self._current_text = utterance
            level_stop = threading.Event()
            level_thread: Optional[threading.Thread] = None
            spoken = False
            try:
                with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                    tmp_path = Path(tmp.name)
                self._synthesize_sync(utterance, tmp_path)

                self._speaking.set()
                if self._on_start:
                    try:
                        self._on_start(utterance)
                    except Exception as exc:  # noqa: BLE001
                        logger.debug("on_start: %s", exc)

                level_thread = threading.Thread(
                    target=self._level_loop,
                    args=(max(0.5, len(utterance) / 14.0), level_stop),
                    daemon=True,
                )
                level_thread.start()
                self._play_file(tmp_path)
                tmp_path.unlink(missing_ok=True)
                spoken = True
            except Exception as exc:  # noqa: BLE001
                logger.exception("Edge TTS failed: %s", exc)
            finally:
                level_stop.set()
                if level_thread is not None:
                    level_thread.join(timeout=0.5)
                self._set_output_level(0.0)

            self._speaking.clear()
            self._current_text = ""
            if self._on_done:
                try:
                    self._on_done(utterance if spoken else "")
                except Exception as exc:  # noqa: BLE001
                    logger.debug("on_done: %s", exc)

    def _drain_fallback(self) -> None:
        while not self._stop.is_set():
            job = self._q.get()
            if job is None:
                break
            logger.warning("Edge TTS unavailable; text only: %s", job.text[:80])
