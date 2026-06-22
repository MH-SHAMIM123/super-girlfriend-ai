"""Relative coordinate map for the 1920×1080 AURA design canvas."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DESIGN_W = 1920
DESIGN_H = 1080
ASPECT_RATIO = DESIGN_W / DESIGN_H
EDGE_MARGIN_PX = 24
GAP_PX = 20
TITLE_BAR_RESERVE_PX = 36

Z_BACKGROUND = 0
Z_HUD = 10
Z_COMMAND_DECK = 20
Z_LAYOUT_DEBUG = 99

REFERENCE_IMAGE = Path(__file__).resolve().parents[4] / (
    "assets/c__Users_Md._Mozammel_Hossan_AppData_Roaming_Cursor_User_workspaceStorage_"
    "81f36791c3dcf9ee848cd9fcf291471c_images_image-69fce0de-4d4e-4190-8013-567b0117aead.png"
)


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h


def rects_overlap(a: Rect, b: Rect, gap: float = 0.0) -> bool:
    return not (
        a.right + gap <= b.x
        or b.right + gap <= a.x
        or a.bottom + gap <= b.y
        or b.bottom + gap <= a.y
    )


def compute_compression(
    view_w: float,
    view_h: float,
    *,
    chrome_h: float = 0.0,
) -> float:
    """Scale factor when the viewport is smaller than the design canvas."""
    if view_w <= 0 or view_h <= 0:
        return 1.0
    eff_h = max(1.0, view_h - chrome_h)
    return min(1.0, view_w / DESIGN_W, eff_h / DESIGN_H)


def clamp_rect(r: Rect, canvas_w: float, canvas_h: float, margin: float = 0.0) -> Rect:
    x = max(margin, r.x)
    y = max(margin, r.y)
    w = max(1.0, min(r.w, canvas_w - margin - x))
    h = max(1.0, min(r.h, canvas_h - margin - y))
    return Rect(x, y, w, h)


@dataclass(frozen=True)
class AuraLayoutSpec:
    top_bar: Rect
    sidebar: Rect
    hero: Rect
    metrics_column: Rect
    bottom_memory: Rect
    bottom_mission: Rect
    bottom_thoughts: Rect
    bottom_health: Rect
    command_deck: Rect

    @classmethod
    def default(cls, width: float = DESIGN_W, height: float = DESIGN_H) -> "AuraLayoutSpec":
        return build_layout(width, height)


def build_layout(
    width: float = DESIGN_W,
    height: float = DESIGN_H,
    *,
    compression: float = 1.0,
) -> AuraLayoutSpec:
    w, h = width, height
    mx = EDGE_MARGIN_PX
    comp = max(0.58, min(1.0, compression))
    gap = max(6.0, GAP_PX * comp)
    top_h = 76.0
    deck_h = max(60.0, 72.0 * comp)
    bottom_h = max(160.0, 172.0 * comp)

    deck_y = h - EDGE_MARGIN_PX - deck_h
    bottom_y = deck_y - gap - bottom_h
    content_top = top_h + gap
    content_bottom = bottom_y - gap

    sidebar_w = 228.0
    metrics_w = 600.0
    hero_x = mx + sidebar_w + gap
    hero_w = w - mx - sidebar_w - gap - metrics_w - gap - mx
    metrics_x = hero_x + hero_w + gap

    hero_panel_w = (hero_w - 2 * gap) / 3.0

    spec = AuraLayoutSpec(
        top_bar=Rect(0, 0, w, top_h),
        sidebar=Rect(mx, content_top, sidebar_w, content_bottom - content_top),
        hero=Rect(hero_x, content_top, hero_w, content_bottom - content_top),
        metrics_column=Rect(metrics_x, content_top, metrics_w, content_bottom - content_top),
        bottom_memory=Rect(hero_x, bottom_y, hero_panel_w, bottom_h),
        bottom_mission=Rect(hero_x + hero_panel_w + gap, bottom_y, hero_panel_w, bottom_h),
        bottom_thoughts=Rect(hero_x + 2 * (hero_panel_w + gap), bottom_y, hero_panel_w, bottom_h),
        bottom_health=Rect(metrics_x, bottom_y, metrics_w, bottom_h),
        command_deck=Rect(mx, deck_y, w - 2 * mx, deck_h),
    )
    return _clamp_spec(spec, w, h)


def _clamp_spec(spec: AuraLayoutSpec, w: float, h: float) -> AuraLayoutSpec:
    m = EDGE_MARGIN_PX
    return AuraLayoutSpec(
        top_bar=clamp_rect(spec.top_bar, w, h, 0),
        sidebar=clamp_rect(spec.sidebar, w, h, m),
        hero=clamp_rect(spec.hero, w, h, m),
        metrics_column=clamp_rect(spec.metrics_column, w, h, m),
        bottom_memory=clamp_rect(spec.bottom_memory, w, h, m),
        bottom_mission=clamp_rect(spec.bottom_mission, w, h, m),
        bottom_thoughts=clamp_rect(spec.bottom_thoughts, w, h, m),
        bottom_health=clamp_rect(spec.bottom_health, w, h, m),
        command_deck=clamp_rect(spec.command_deck, w, h, m),
    )


def layout_fits_canvas(spec: AuraLayoutSpec, width: float = DESIGN_W, height: float = DESIGN_H) -> bool:
    for r in iter_layout_regions(spec):
        _, rect = r
        if rect.x < 0 or rect.y < 0 or rect.right > width or rect.bottom > height:
            return False
    return True


def validate_layout(spec: AuraLayoutSpec, width: float = DESIGN_W, height: float = DESIGN_H) -> list[str]:
    issues: list[str] = []
    if not layout_fits_canvas(spec, width, height):
        issues.append("one or more rects exceed canvas bounds")

    gap = 4.0
    pairs = (
        ("sidebar", spec.sidebar, "hero", spec.hero),
        ("hero", spec.hero, "metrics_column", spec.metrics_column),
        ("hero", spec.hero, "bottom_memory", spec.bottom_memory),
        ("metrics_column", spec.metrics_column, "bottom_health", spec.bottom_health),
        ("bottom_thoughts", spec.bottom_thoughts, "bottom_health", spec.bottom_health),
        ("command_deck", spec.command_deck, "bottom_memory", spec.bottom_memory),
    )
    for name_a, rect_a, name_b, rect_b in pairs:
        if rects_overlap(rect_a, rect_b, gap=gap):
            issues.append(f"{name_a} overlaps {name_b}")
    return issues


def iter_layout_regions(spec: AuraLayoutSpec) -> tuple[tuple[str, Rect], ...]:
    return (
        ("top_bar", spec.top_bar),
        ("sidebar", spec.sidebar),
        ("hero", spec.hero),
        ("metrics_column", spec.metrics_column),
        ("bottom_memory", spec.bottom_memory),
        ("bottom_mission", spec.bottom_mission),
        ("bottom_thoughts", spec.bottom_thoughts),
        ("bottom_health", spec.bottom_health),
        ("command_deck", spec.command_deck),
    )


EXPECTED_REGION_NAMES = tuple(name for name, _ in iter_layout_regions(AuraLayoutSpec.default()))
