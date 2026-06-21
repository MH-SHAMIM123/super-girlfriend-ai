"""Pipeline trace types for command hierarchy visibility."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PipelineStage:
    """One step in an orchestration turn."""

    name: str
    status: str
    detail: str = ""


def stages_tuple(*items: PipelineStage) -> tuple[PipelineStage, ...]:
    return tuple(items)
