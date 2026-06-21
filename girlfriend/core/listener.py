"""
Microphone speech recognition with background listening and ducking support.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

logger = logging.getLogger(__name__)


class VoiceListener:
    """
    Wraps speech_recognition for push-to-talk or continuous background listens.
    `should_duck` can pause recognition while TTS is active to avoid feedback.
    """

    def __init__(
        self,
        *,
        energy_threshold: int = 300,
        dynamic_energy_threshold: bool = True,
        pause_threshold: float = 0.8,
        phrase_time_limit: Optional[float] = 12.0,
        non_speaking_duration: float = 0.6,
        should_duck: Optional[Callable[[], bool]] = None,
        language: str = "en-US",
    ) -> None:
        self._energy_threshold = int(energy_threshold)
        self._dynamic_energy_threshold = bool(dynamic_energy_threshold)
        self._pause_threshold = float(pause_threshold)
        self._phrase_time_limit = phrase_time_limit
        self._non_speaking_duration = float(non_speaking_duration)
        self._should_duck = should_duck
        self._language = language

        self._recognizer = None
        self._microphone = None
        self._bg_stopper: Optional[Callable[[], bool]] = None
        self._lock = threading.RLock()
        self._running = threading.Event()

        self._init_devices()

    def _init_devices(self) -> None:
        try:
            import speech_recognition as sr  # type: ignore import-not-found
        except ImportError as exc:
            raise RuntimeError(
                "speech_recognition is required for VoiceListener. "
                "Install dependencies from requirements.txt."
            ) from exc

        self._recognizer = sr.Recognizer()
        self._recognizer.energy_threshold = self._energy_threshold
        self._recognizer.dynamic_energy_threshold = self._dynamic_energy_threshold
        self._recognizer.pause_threshold = self._pause_threshold
        self._recognizer.non_speaking_duration = self._non_speaking_duration

        try:
            self._microphone = sr.Microphone()
        except (OSError, AttributeError):
            try:
                from girlfriend.core.sounddevice_microphone import SoundDeviceMicrophone
                self._microphone = SoundDeviceMicrophone()
            except Exception as sd_exc:
                raise RuntimeError(
                    "Microphone unavailable. Install PyAudio (requires MSVC Build "
                    "Tools on Windows) or install sounddevice."
                ) from sd_exc

        with self._microphone as source:
            self._recognizer.adjust_for_ambient_noise(source, duration=0.6)

    def adjust_for_ambient_noise(self, duration: float = 1.0) -> None:
        if self._microphone is None or self._recognizer is None:
            return
        import speech_recognition as sr  # type: ignore import-not-found

        try:
            with self._microphone as source:
                self._recognizer.adjust_for_ambient_noise(source, duration=duration)
        except sr.WaitTimeoutError:
            logger.info("Ambient calibration timed out; keeping current thresholds.")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Ambient calibration failed: %s", exc)

    def listen_once(
        self,
        timeout: float = 8.0,
        phrase_time_limit: Optional[float] = None,
    ) -> str:
        import speech_recognition as sr  # type: ignore import-not-found

        if self._recognizer is None or self._microphone is None:
            raise RuntimeError("Listener not initialized.")

        if self._should_duck and self._should_duck():
            time.sleep(0.05)
            return ""

        try:
            with self._microphone as source:
                audio = self._recognizer.listen(
                    source,
                    timeout=timeout,
                    phrase_time_limit=phrase_time_limit or self._phrase_time_limit,
                )
        except sr.WaitTimeoutError:
            return ""

        return self._transcribe(audio)

    def start_background(
        self,
        on_phrase: Callable[[str], None],
        on_error: Optional[Callable[[Exception], None]] = None,
    ) -> None:
        import speech_recognition as sr  # type: ignore import-not-found

        with self._lock:
            self.stop_background()
            if self._recognizer is None or self._microphone is None:
                raise RuntimeError("Listener not initialized.")

            def _callback(_recognizer, audio) -> None:
                if self._should_duck and self._should_duck():
                    return
                try:
                    text = self._transcribe(audio)
                    if text:
                        on_phrase(text)
                except Exception as exc:  # noqa: BLE001
                    if on_error:
                        on_error(exc)
                    else:
                        logger.debug("Background listen error: %s", exc)

            self._bg_stopper = self._recognizer.listen_in_background(
                self._microphone,
                _callback,
                phrase_time_limit=self._phrase_time_limit,
            )
            self._running.set()

    def stop_background(self) -> None:
        with self._lock:
            if self._bg_stopper is not None:
                try:
                    self._bg_stopper(wait_for_stop=False)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("stop_background: %s", exc)
                self._bg_stopper = None
            self._running.clear()

    def is_background_running(self) -> bool:
        return self._running.is_set()

    def _transcribe(self, audio) -> str:
        import speech_recognition as sr  # type: ignore import-not-found

        assert self._recognizer is not None

        try:
            return self._recognizer.recognize_google(audio, language=self._language)
        except sr.UnknownValueError:
            return ""
        except sr.RequestError as exc:
            logger.warning("Google STT unavailable (%s); trying offline engines.", exc)
            try:
                return self._transcribe_offline(audio)
            except RuntimeError as offline_exc:
                raise RuntimeError(
                    "Speech recognition failed: Google STT unavailable and "
                    "no offline engine produced text."
                ) from offline_exc

    def _transcribe_offline(self, audio) -> str:
        import speech_recognition as sr  # type: ignore import-not-found

        assert self._recognizer is not None
        rec = self._recognizer

        whisper_fn = getattr(rec, "recognize_whisper", None)
        if callable(whisper_fn):
            try:
                lang = self._language[:2] if len(self._language) >= 2 else "en"
                return whisper_fn(audio, language=lang)
            except sr.RequestError:
                logger.info("Whisper backend rejected the audio chunk.")
            except Exception as exc:  # noqa: BLE001
                logger.debug("Whisper failed: %s", exc)

        try:
            return rec.recognize_sphinx(audio)
        except sr.RequestError:
            logger.info("CMU Sphinx unavailable.")
        except Exception as exc:  # noqa: BLE001
            logger.debug("Sphinx failed: %s", exc)

        raise RuntimeError(
            "Offline speech recognition failed: install PocketSphinx or "
            "configure a working Google STT environment."
        )
