"""
Centralized secret access and lightweight process rate limiting.

Secrets are read only from the process environment (never from source files).
Optional ``SGF_DATABASE_URL`` overrides the default SQLite file under the data
directory. Orchestration rate limits use ``SGF_ORCH_RATE_MAX`` /
``SGF_ORCH_RATE_WINDOW_SEC`` (disabled when max is 0).
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from typing import Deque, Optional

logger = logging.getLogger(__name__)

# Canonical env keys for cloud / integration credentials (documentation + helpers).
SECRET_ENV_KEYS = frozenset(
    {
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "OPENAI_ORG_ID",
        "ANTHROPIC_API_KEY",
        "HUGGINGFACE_API_TOKEN",
        "SMART_HOME_WEBHOOK_URL",
    }
)


class SecurityManager:
    """Read-only accessors for configuration and secrets (environment only)."""

    @staticmethod
    def get_env(name: str, *, default: Optional[str] = None) -> Optional[str]:
        """Return stripped env value, or *default* if unset or empty."""
        raw = os.environ.get(name)
        if raw is None:
            return default
        stripped = raw.strip()
        return stripped if stripped else default

    @staticmethod
    def get_optional_secret(name: str) -> Optional[str]:
        """Same as ``get_env``; use for API keys and tokens (never log return value)."""
        return SecurityManager.get_env(name)

    @staticmethod
    def get_database_url() -> Optional[str]:
        """
        Full SQLAlchemy URL for the primary app database, if ``SGF_DATABASE_URL`` is set.

        When unset, callers should use the default SQLite path under the runtime data dir.
        """
        return SecurityManager.get_env("SGF_DATABASE_URL")

    @staticmethod
    def redacted_database_hint(url: str) -> str:
        """Safe one-line description for logs/health (passwords omitted)."""
        try:
            from sqlalchemy.engine import make_url

            u = make_url(url)
            return u.render_as_string(hide_password=True)
        except Exception:  # noqa: BLE001
            return "(invalid SGF_DATABASE_URL)"


class ProcessRateLimiter:
    """
    Fixed-window style limiter using monotonic timestamps (thread-safe).

    When ``max_calls`` is 0, ``allow`` always returns True (disabled).
    """

    __slots__ = ("_lock", "_max", "_period", "_times")

    def __init__(self, max_calls: int, period_seconds: float) -> None:
        self._max = max(0, int(max_calls))
        self._period = max(0.001, float(period_seconds))
        self._times: Deque[float] = deque()
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls) -> ProcessRateLimiter:
        raw_max = os.environ.get("SGF_ORCH_RATE_MAX", "0").strip() or "0"
        raw_win = os.environ.get("SGF_ORCH_RATE_WINDOW_SEC", "60").strip() or "60"
        try:
            max_calls = int(raw_max)
        except ValueError:
            logger.warning("Invalid SGF_ORCH_RATE_MAX=%r; rate limit disabled.", raw_max)
            max_calls = 0
        try:
            window = float(raw_win)
        except ValueError:
            logger.warning("Invalid SGF_ORCH_RATE_WINDOW_SEC=%r; using 60s.", raw_win)
            window = 60.0
        return cls(max_calls=max_calls, period_seconds=window)

    def allow(self) -> bool:
        """Reserve one slot; return False if the window is saturated."""
        if self._max <= 0:
            return True
        now = time.monotonic()
        with self._lock:
            while self._times and self._times[0] <= now - self._period:
                self._times.popleft()
            if len(self._times) >= self._max:
                return False
            self._times.append(now)
            return True
