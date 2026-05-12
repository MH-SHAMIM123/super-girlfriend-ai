"""Normalize exceptions into log records and user-safe messages."""

from __future__ import annotations

import logging
import traceback
from typing import Any, Optional

logger = logging.getLogger(__name__)


def log_exception(exc: BaseException, context: str = "") -> None:
    """Writes a full traceback to the application log."""
    prefix = f"{context}: " if context else ""
    logger.error("%s%s", prefix, exc, exc_info=True)


def user_message_from_exception(exc: BaseException, fallback: str) -> str:
    """Returns a concise string suitable for on-screen display."""
    if isinstance(exc, TimeoutError):
        return "That operation timed out. Please try again."
    if isinstance(exc, MemoryError):
        return "The system ran out of memory while processing that request."
    if isinstance(exc, OSError):
        return f"A system error occurred: {exc}"
    if isinstance(exc, ValueError):
        return f"Invalid input: {exc}"
    return fallback


def format_traceback(exc: BaseException) -> str:
    return "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))


def safe_extra(extra: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Strips non-string values that some logging backends reject."""
    if not extra:
        return {}
    out: dict[str, Any] = {}
    for k, v in extra.items():
        try:
            out[str(k)] = v if isinstance(v, (str, int, float, bool)) else repr(v)
        except Exception:  # noqa: BLE001
            out[str(k)] = "<unserializable>"
    return out
