"""ControlRegistry tests."""

from __future__ import annotations

from girlfriend.domain.modes import OrchestrationMode
from girlfriend.services.control_registry import ControlRegistry


def test_manual_mode_blocks_llm() -> None:
    control = ControlRegistry()
    assert control.llm_allowed() is True
    control.set_mode(OrchestrationMode.MANUAL)
    assert control.llm_allowed() is False


def test_module_disable() -> None:
    control = ControlRegistry()
    assert control.is_module_enabled("weather") is True
    control.set_module_enabled("weather", False)
    assert control.is_module_enabled("weather") is False
