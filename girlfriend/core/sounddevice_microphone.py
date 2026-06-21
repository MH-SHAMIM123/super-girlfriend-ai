"""SoundDevice-based microphone source for speech_recognition (PyAudio-free)."""

from __future__ import annotations

import logging
import importlib
from typing import Optional

import sounddevice as sd
import numpy as np

logger = logging.getLogger(__name__)

SAMPLE_WIDTH = 2  # int16


def _get_audio_source():
    sr = importlib.import_module("speech_recognition")
    return sr.AudioSource


class SoundDeviceMicrophoneStream:
    def __init__(self, sd_stream: sd.InputStream):
        self._sd_stream = sd_stream

    def read(self, size: int) -> bytes:
        data, _ = self._sd_stream.read(size)
        return np.ascontiguousarray(data).tobytes()

    def close(self) -> None:
        try:
            if not self._sd_stream.stopped:
                self._sd_stream.stop()
        finally:
            self._sd_stream.close()


class SoundDeviceMicrophone(_get_audio_source()):
    SAMPLE_WIDTH = SAMPLE_WIDTH
    CHUNK = 1024

    def __init__(
        self,
        device_index: Optional[int] = None,
        sample_rate: Optional[int] = None,
        chunk_size: int = 1024,
    ) -> None:
        self.device_index = device_index
        self.CHUNK = chunk_size

        if sample_rate is not None:
            self.SAMPLE_RATE = sample_rate
        else:
            device_info = sd.query_devices(device_index, kind="input")
            self.SAMPLE_RATE = int(device_info.get("default_samplerate", 16000))

        self.stream: Optional[SoundDeviceMicrophoneStream] = None

    def __enter__(self) -> SoundDeviceMicrophone:
        sd_stream = sd.InputStream(
            device=self.device_index,
            samplerate=self.SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=self.CHUNK,
        )
        sd_stream.__enter__()
        self.stream = SoundDeviceMicrophoneStream(sd_stream)
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        if self.stream is not None:
            self.stream.close()
            self.stream = None

    @staticmethod
    def list_microphone_names():
        devices = sd.query_devices()
        result = []
        for i, dev in enumerate(devices):
            if dev.get("max_input_channels", 0) > 0:
                result.append(dev.get("name"))
        return result
