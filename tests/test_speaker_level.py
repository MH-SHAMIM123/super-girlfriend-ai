"""Speaker output level tests."""

from __future__ import annotations

import threading
import time

from girlfriend.core.speaker import Speaker


def test_output_level_idle_is_zero() -> None:
    speaker = Speaker()
    assert speaker.output_level() == 0.0


def test_level_loop_emits_nonzero_while_speaking() -> None:
    speaker = Speaker(volume=0.9)
    speaker._speaking.set()
    stop = threading.Event()
    thread = threading.Thread(
        target=speaker._level_loop,
        args=("Hello there, this is a test utterance.", stop),
        daemon=True,
    )
    thread.start()
    time.sleep(0.08)
    level = speaker.output_level()
    stop.set()
    thread.join(timeout=1.0)
    assert level > 0.1
    assert speaker.output_level() == 0.0
