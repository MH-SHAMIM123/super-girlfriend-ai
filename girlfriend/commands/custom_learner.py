"""
Custom phrase learning: capture user-defined triggers and safe actions.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from girlfriend.core.command_center import CommandContext, CommandResult


def try_handle(ctx: "CommandContext", text: str) -> Optional["CommandResult"]:
    from girlfriend.core.command_center import CommandResult

    raw = text.strip()
    low = raw.lower()

    learn_match = re.match(
        r"^learn:\s*when\s+i\s+say\s+(.+?)\s+you\s+do\s+(.+)$",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if learn_match:
        trigger = learn_match.group(1).strip().strip('"').strip("'")
        action = learn_match.group(2).strip().strip('"').strip("'")
        if not trigger or not action:
            return CommandResult(
                True,
                "Please give both a trigger phrase and an action after learn:.",
                "thinking",
                "custom_learner",
            )
        ctx.memory.add_custom_command(trigger, action)
        return CommandResult(
            True,
            f"Got it. When you say {trigger!r}, I will do: {action!r}.",
            "happy",
            "custom_learner",
        )

    if low.startswith("what happens when i say"):
        rest = raw[len("what happens when i say") :].strip().strip("?").strip('"').strip("'")
        if not rest:
            return CommandResult(
                True,
                "Tell me the phrase you want me to look up.",
                "listening",
                "custom_learner",
            )
        key = rest.lower()
        for row in ctx.memory.list_custom_commands():
            if row["trigger"].lower() == key:
                return CommandResult(
                    True,
                    f"When you say {row['trigger']!r}, I run: {row['action']!r}.",
                    "happy",
                    "custom_learner",
                )
        return CommandResult(
            True,
            f"I do not have a learned command for {rest!r}.",
            "thinking",
            "custom_learner",
        )

    forget_match = re.match(
        r"^forget\s+the\s+command\s+(.+)$", raw, flags=re.IGNORECASE | re.DOTALL
    )
    if forget_match:
        phrase = forget_match.group(1).strip().strip('"').strip("'")
        deleted = ctx.memory.delete_custom_command(phrase)
        if deleted:
            return CommandResult(
                True,
                f"I forgot the command tied to {phrase!r}.",
                "happy",
                "custom_learner",
            )
        return CommandResult(
            True,
            f"I could not find a learned command for {phrase!r}.",
            "thinking",
            "custom_learner",
        )

    if low in ("show all my custom commands", "list my custom commands"):
        rows = ctx.memory.list_custom_commands()
        if not rows:
            return CommandResult(
                True,
                "You have not taught me any custom commands yet.",
                "listening",
                "custom_learner",
            )
        lines = [f"{i+1}. {r['trigger']} -> {r['action']}" for i, r in enumerate(rows)]
        return CommandResult(
            True,
            "Here are your custom commands:\n" + "\n".join(lines),
            "happy",
            "custom_learner",
        )

    if low == "reset my commands now":
        ctx.memory.clear_custom_commands()
        path = ctx.data_dir / "learned_commands.json"
        path.write_text(json.dumps({"commands": []}, indent=2), encoding="utf-8")
        return CommandResult(
            True,
            "All custom commands have been cleared from my memory.",
            "listening",
            "custom_learner",
        )

    if low == "reset my commands":
        return CommandResult(
            True,
            "That will delete every custom command. Say reset my commands now to confirm.",
            "thinking",
            "custom_learner",
        )

    return None
