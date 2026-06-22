"""
High-level voice pipeline: wake phrases, microphone listener, and async TTS.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Iterable, Optional, Sequence, Union

from girlfriend.core.listener import VoiceListener
from girlfriend.core.speaker import Speaker
from girlfriend.core.wake_word_detector import WakeWordDetector

logger = logging.getLogger(__name__)

_DEFAULT_WAKE_PHRASES: tuple[str, ...] = (
    "hey super girlfriend",
    "super girlfriend",
    "hey girlfriend",
    "girlfriend",
    "হেই সুপার গার্লফ্রেন্ড",
)


def _create_speaker(
    *,
    tts_engine: str,
    tts_voice: str,
    tts_rate: int,
    tts_volume: float,
    on_start: Optional[Callable[[str], None]],
    on_done: Optional[Callable[[str], None]],
) -> Union[Speaker, "EdgeSpeaker"]:
    engine = (tts_engine or "pyttsx3").strip().lower()
    if engine == "edge":
        from girlfriend.core.edge_speaker import EdgeSpeaker

        rate_pct = max(-50, min(50, int((tts_rate - 178) / 2)))
        return EdgeSpeaker(
            voice=tts_voice or "bn-BD-NabanitaNeural",
            rate=f"{rate_pct:+d}%",
            volume=tts_volume,
            on_start=on_start,
            on_done=on_done,
        )
    return Speaker(
        rate=tts_rate,
        volume=tts_volume,
        on_start=on_start,
        on_done=on_done,
    )


class VoiceEngine:
    """
    Coordinates STT and TTS. Recognition ducks while the speaker is active to
    reduce acoustic echo. Optional wake-word gating routes commands.
    """

    def __init__(
        self,
        *,
        require_wake_word: bool = True,
        wake_phrases: Optional[Sequence[str]] = None,
        language: str = "en-US",
        stt_engine: str = "auto",
        vosk_model_path: Optional[str] = None,
        tts_engine: str = "pyttsx3",
        tts_voice: str = "bn-BD-NabanitaNeural",
        tts_rate: int = 178,
        tts_volume: float = 0.95,
        enable_microphone: bool = True,
        on_tts_start: Optional[Callable[[str], None]] = None,
        on_tts_done: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._require_wake_word = bool(require_wake_word)
        phrases: Iterable[str] = wake_phrases or _DEFAULT_WAKE_PHRASES
        self.wake_detector = WakeWordDetector(phrases=tuple(phrases))

        self.speaker = _create_speaker(
            tts_engine=tts_engine,
            tts_voice=tts_voice,
            tts_rate=tts_rate,
            tts_volume=tts_volume,
            on_start=on_tts_start,
            on_done=on_tts_done,
        )
        self.listener: Optional[VoiceListener] = None
        if enable_microphone:
            self.listener = VoiceListener(
                should_duck=self.speaker.is_speaking,
                language=language,
                stt_engine=stt_engine,
                vosk_model_path=vosk_model_path,
            )

        self._executor = ThreadPoolExecutor(
            max_workers=2,
            thread_name_prefix="VoiceEngine",
        )
        self._error_handler: Optional[Callable[[Exception], None]] = None

    def calibrate_mic(self, seconds: float = 1.0) -> None:
        if self.listener is None:
            return
        self.listener.adjust_for_ambient_noise(duration=seconds)

    def speak(self, text: str, *, interrupt: bool = False) -> None:
        self.speaker.speak(text, interrupt=interrupt)

    def is_speaking(self) -> bool:
        return self.speaker.is_speaking()

    def stop_speaking(self) -> None:
        self.speaker.stop_speech()

    def process_transcript(self, transcript: str) -> tuple[bool, str]:
        """
        Returns (accepted, command_text).
        When wake words are required, `accepted` is True only if the wake
        phrase is present (command may still be empty).
        """
        text = transcript.strip()
        if not text:
            return False, ""
        if not self._require_wake_word:
            return True, text
        return self.wake_detector.extract_command(text)

    def listen_once(self, timeout: float = 8.0) -> str:
        if self.listener is None:
            return ""
        return self.listener.listen_once(timeout=timeout)

    def start_background_listening(
        self,
        on_command_text: Callable[[str], None],
        *,
        on_listener_error: Optional[Callable[[Exception], None]] = None,
    ) -> None:
        """
        Begins non-blocking microphone capture. Delivered text is already
        wake-filtered when `require_wake_word` is enabled.
        """

        def _route_phrase(phrase: str) -> None:
            accepted, command = self.process_transcript(phrase)
            if not accepted:
                logger.debug("Ignored non-wake phrase: %s", phrase)
                return
            if not command:
                logger.debug("Wake detected with empty payload.")
                return
            logger.debug("Voice command accepted: %s", command[:120])
            self._executor.submit(self._safe_dispatch, command, on_command_text)

        if self.listener is None:
            logger.debug("Microphone disabled; skipping background listening.")
            return
        self.listener.start_background(
            on_phrase=_route_phrase,
            on_error=on_listener_error,
        )

    def _safe_dispatch(
        self,
        command: str,
        handler: Callable[[str], None],
    ) -> None:
        try:
            handler(command)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Command handler failed: %s", exc)
            if self._error_handler:
                try:
                    self._error_handler(exc)
                except Exception as inner:  # noqa: BLE001
                    logger.debug("error_handler failed: %s", inner, exc_info=True)

    def stop_background_listening(self) -> None:
        if self.listener is not None:
            self.listener.stop_background()

    def set_error_handler(self, handler: Optional[Callable[[Exception], None]]) -> None:
        self._error_handler = handler

    def shutdown(self) -> None:
        self.stop_background_listening()
        self._executor.shutdown(wait=False, cancel_futures=True)
        self.speaker.stop(drain=False)

    def start_services(self) -> None:
        self.speaker.start()
