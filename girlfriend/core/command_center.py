"""
Routes natural-language input to concrete command handlers with memory-backed
custom triggers and safe execution of learned actions.
"""

from __future__ import annotations

import importlib
import logging
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from girlfriend.core.memory_system import MemorySystem

logger = logging.getLogger(__name__)


@dataclass
class CommandContext:
    """Per-request context shared with all command modules."""

    memory: MemorySystem
    speak: Callable[[str], None]
    data_dir: Path
    profile_name: str


@dataclass
class CommandResult:
    """Outcome of a command attempt."""

    handled: bool
    reply: str
    emotion: str
    source: str


_HANDLER_MODULE_NAMES: tuple[str, ...] = (
    # Social first: multi-turn WhatsApp flow must win over generic emotion phrases.
    "girlfriend.commands.social_media",
    "girlfriend.commands.girlfriend_emotions",
    "girlfriend.commands.custom_learner",
    "girlfriend.commands.system_commands",
    "girlfriend.commands.app_launcher",
    "girlfriend.commands.web_automation",
    "girlfriend.commands.file_manager",
    "girlfriend.commands.media_control",
    "girlfriend.commands.smart_home",
)


class CommandCenter:
    """Dispatches user text to the first handler that claims the utterance."""

    def __init__(self, memory: Optional[MemorySystem] = None) -> None:
        self._memory = memory or MemorySystem()
        self._handlers: Optional[list[Callable[..., Optional[CommandResult]]]] = None

    @property
    def memory(self) -> MemorySystem:
        return self._memory

    def _load_handlers(self) -> list[Callable[..., Optional[CommandResult]]]:
        if self._handlers is not None:
            return self._handlers
        loaded: list[Callable[..., Optional[CommandResult]]] = []
        for mod_name in _HANDLER_MODULE_NAMES:
            try:
                mod = importlib.import_module(mod_name)
            except ImportError as exc:
                logger.error("Failed to import command module %s: %s", mod_name, exc)
                continue
            fn = getattr(mod, "try_handle", None)
            if callable(fn):
                loaded.append(fn)
            else:
                logger.error("Module %s has no callable try_handle", mod_name)
        self._handlers = loaded
        return loaded

    def _profile_name(self) -> str:
        prof = self._memory.get_primary_profile()
        if prof and prof.name:
            return str(prof.name)
        return "Shamim"

    def build_context(self, speak: Callable[[str], None]) -> CommandContext:
        return CommandContext(
            memory=self._memory,
            speak=speak,
            data_dir=self._memory.db_path.parent,
            profile_name=self._profile_name(),
        )

    def _match_custom_command(self, text: str) -> Optional[tuple[str, str]]:
        lowered = text.strip().lower()
        if not lowered:
            return None
        for row in self._memory.list_custom_commands():
            trig = str(row.get("trigger", "")).strip().lower()
            if not trig:
                continue
            if trig in lowered or lowered.startswith(trig):
                action = str(row.get("action", "")).strip()
                return trig, action
        return None

    def _execute_learned_action(
        self, ctx: CommandContext, action: str, trigger: str
    ) -> CommandResult:
        raw = action.strip()
        low = raw.lower()
        if low.startswith("say:"):
            msg = raw[4:].strip()
            if not msg:
                return CommandResult(
                    True,
                    "That learned command has an empty say: action.",
                    "thinking",
                    "custom_command",
                )
            return CommandResult(True, msg, "happy", "custom_command")

        if low.startswith("open:"):
            target = raw[5:].strip()
            if not target:
                return CommandResult(
                    True,
                    "That learned command has an empty open: target.",
                    "thinking",
                    "custom_command",
                )
            webbrowser.open(target)
            return CommandResult(
                True,
                f"Opened {target} for you.",
                "happy",
                "custom_command",
            )

        if low.startswith("launch:"):
            app = raw[7:].strip()
            if not app:
                return CommandResult(
                    True,
                    "That learned command has an empty launch: target.",
                    "thinking",
                    "custom_command",
                )
            mod = importlib.import_module("girlfriend.commands.app_launcher")
            launch_result = mod.launch_application(app)
            return CommandResult(
                True,
                launch_result.message,
                launch_result.emotion,
                "custom_command",
            )

        if low.startswith("notify:"):
            msg = raw[7:].strip()
            if not msg:
                msg = "Reminder"
            return CommandResult(
                True,
                msg,
                "listening",
                "custom_command",
            )

        return CommandResult(
            True,
            "I matched a learned command but the action must start with one of: "
            "say:, open:, launch:, notify:. "
            f"Trigger was {trigger!r}.",
            "thinking",
            "custom_command",
        )

    def dispatch(self, text: str, speak: Callable[[str], None]) -> CommandResult:
        stripped = text.strip()
        if not stripped:
            return CommandResult(False, "", "neutral", "none")

        ctx = self.build_context(speak)

        custom = self._match_custom_command(stripped)
        if custom is not None:
            trig, action = custom
            result = self._execute_learned_action(ctx, action, trig)
            return result

        for handler in self._load_handlers():
            try:
                outcome = handler(ctx, stripped)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Command handler %s crashed: %s", handler, exc)
                continue
            if outcome is None:
                continue
            if outcome.handled:
                return outcome

        return CommandResult(False, "", "neutral", "none")
