"""Responsive breakpoint tests."""

from __future__ import annotations

from girlfriend.domain.modes import Breakpoint, breakpoint_for_width


def test_breakpoint_thresholds() -> None:
    assert breakpoint_for_width(1600) == Breakpoint.WIDE
    assert breakpoint_for_width(1200) == Breakpoint.MEDIUM
    assert breakpoint_for_width(800) == Breakpoint.NARROW
