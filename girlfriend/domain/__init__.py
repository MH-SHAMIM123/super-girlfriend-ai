"""Domain types shared across UI, services, and commands (no Qt imports)."""

from girlfriend.domain.emotions import (
    EMOTION_BLUSHING,
    EMOTION_HAPPY,
    EMOTION_LISTENING,
    EMOTION_LOVING,
    EMOTION_NEUTRAL,
    EMOTION_PLAYFUL,
    EMOTION_SAD,
    EMOTION_THINKING,
    HAPPY_EMOTIONS,
    classify_user_message,
    emotion_for_outcome,
)
from girlfriend.domain.modes import Breakpoint, OrchestrationMode
from girlfriend.domain.pipeline import PipelineStage
from girlfriend.domain.telemetry import TelemetrySnapshot

__all__ = [
    "EMOTION_BLUSHING",
    "EMOTION_HAPPY",
    "EMOTION_LISTENING",
    "EMOTION_LOVING",
    "EMOTION_NEUTRAL",
    "EMOTION_PLAYFUL",
    "EMOTION_SAD",
    "EMOTION_THINKING",
    "HAPPY_EMOTIONS",
    "Breakpoint",
    "OrchestrationMode",
    "PipelineStage",
    "TelemetrySnapshot",
    "classify_user_message",
    "emotion_for_outcome",
]
