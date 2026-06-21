"""Edge TTS speaker smoke tests (no network required)."""

from __future__ import annotations

import queue
from unittest.mock import MagicMock, patch

from girlfriend.core.edge_speaker import EdgeSpeaker, _SpeakJob


def test_speak_queues_job() -> None:
    speaker = EdgeSpeaker(voice="bn-BD-NabanitaNeural")
    speaker.start()
    speaker.speak("হ্যালো")
    assert not speaker._q.empty()
    job = speaker._q.get_nowait()
    assert isinstance(job, _SpeakJob)
    assert job.text == "হ্যালো"
    speaker.stop(drain=False)


def test_output_level_idle() -> None:
    speaker = EdgeSpeaker()
    assert speaker.output_level() == 0.0


@patch("girlfriend.core.edge_speaker.asyncio.run")
@patch("girlfriend.core.edge_speaker.tempfile.NamedTemporaryFile")
def test_worker_playback_mocked(mock_tmp, mock_asyncio_run) -> None:
    import sys

    mock_tmp.return_value.__enter__.return_value.name = "fake.mp3"
    on_done = MagicMock()
    sys.modules["edge_tts"] = MagicMock()

    speaker = EdgeSpeaker(on_start=MagicMock(), on_done=on_done)
    speaker._q = queue.Queue()
    speaker._stop.clear()

    with patch.object(speaker, "_play_file", return_value=0.5):
        speaker._q.put(_SpeakJob(text="test", interrupt_prior=False))
        speaker._q.put(None)
        speaker._worker()

    on_done.assert_called_once()
    assert speaker.output_level() == 0.0
    sys.modules.pop("edge_tts", None)
