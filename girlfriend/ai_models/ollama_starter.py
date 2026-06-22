"""
Best-effort Ollama launcher when the binary is installed but the server is down.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
import time
from typing import Optional

logger = logging.getLogger(__name__)

_started = False


def _ollama_binary() -> Optional[str]:
    return shutil.which("ollama")


def is_ollama_running(base_url: str = "http://127.0.0.1:11434") -> bool:
    try:
        import httpx

        url = base_url.rstrip("/") + "/api/tags"
        with httpx.Client(timeout=1.5) as client:
            resp = client.get(url)
            return resp.status_code == 200
    except Exception:  # noqa: BLE001
        return False


def ensure_ollama_running(*, wait_sec: float = 8.0) -> bool:
    """Start ``ollama serve`` in the background if installed but not reachable."""
    global _started
    if _started or is_ollama_running():
        return is_ollama_running()

    binary = _ollama_binary()
    if not binary:
        logger.debug("Ollama binary not found on PATH.")
        return False

    try:
        kwargs: dict = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(
            [binary, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            **kwargs,
        )
        _started = True
        logger.info("Started Ollama server in background.")
    except OSError as exc:
        logger.warning("Could not start Ollama: %s", exc)
        return False

    deadline = time.monotonic() + wait_sec
    while time.monotonic() < deadline:
        if is_ollama_running():
            return True
        time.sleep(0.4)
    return is_ollama_running()
