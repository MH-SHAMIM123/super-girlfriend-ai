"""Relative coordinate map for the 1920×1080 holographic design canvas."""

from __future__ import annotations

from dataclasses import dataclass

DESIGN_W = 1920
DESIGN_H = 1080
ASPECT_RATIO = DESIGN_W / DESIGN_H  # 16:9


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

    def anchored_bottom(self, canvas_h: float, bottom_margin: float = 0.0) -> "Rect":
        """Return rect anchored so its bottom edge sits above ``bottom_margin``."""
        y = canvas_h - bottom_margin - self.h
        return Rect(self.x, y, self.w, self.h)

    def centered_x(self, canvas_w: float) -> "Rect":
        return Rect((canvas_w - self.w) / 2.0, self.y, self.w, self.h)


@dataclass(frozen=True)
class LayoutSpec:
    """HUD layout computed from fractional anchors — scales to any 16:9 canvas."""

    header: Rect
    chat: Rect
    avatar: Rect
    system_status: Rect
    network: Rect
    diagnostics: Rect
    command_row1: tuple[Rect, ...]
    command_row2: tuple[Rect, ...]
    radar: Rect
    footer: Rect

    @classmethod
    def default(cls, width: float = DESIGN_W, height: float = DESIGN_H) -> "LayoutSpec":
        return build_layout(width, height)


def build_layout(width: float = DESIGN_W, height: float = DESIGN_H) -> LayoutSpec:
    """
    Build a 16:9 layout with bottom-anchored command deck, radar, and footer.

    All positions derive from fractions of ``width``/``height`` so the full HUD
    fits inside the scene rect on any viewport scale.
    """
    w, h = width, height
    mx = w * 0.021
    side_w = w * 0.188
    gap_x = w * 0.021
    gap_y = h * 0.008
    bottom_pad = h * 0.012

    footer_h = h * 0.046
    radar_h = h * 0.118
    radar_w = w * 0.156
    cmd2_h = h * 0.051
    cmd1_h = h * 0.056
    btn1_w = w * 0.146
    btn2_w = w * 0.135

    footer = Rect(0, 0, w * 0.312, footer_h).centered_x(w).anchored_bottom(h, bottom_pad)
    radar = Rect(0, 0, radar_w, radar_h).centered_x(w).anchored_bottom(
        h, bottom_pad + footer_h + gap_y
    )

    cmd2_bottom = bottom_pad + footer_h + gap_y + radar_h + gap_y
    cmd2_y = h - cmd2_bottom - cmd2_h
    row2_total = 3 * btn2_w + 2 * gap_x
    row2_x0 = (w - row2_total) / 2.0
    command_row2 = tuple(
        Rect(row2_x0 + i * (btn2_w + gap_x), cmd2_y, btn2_w, cmd2_h) for i in range(3)
    )

    cmd1_y = cmd2_y - gap_y - cmd1_h
    row1_total = 3 * btn1_w + 2 * gap_x
    row1_x0 = (w - row1_total) / 2.0
    command_row1 = tuple(
        Rect(row1_x0 + i * (btn1_w + gap_x), cmd1_y, btn1_w, cmd1_h) for i in range(3)
    )

    content_top = h * 0.139
    content_bottom = cmd1_y - gap_y

    header = Rect(w * 0.344, h * 0.018, w * 0.312, h * 0.102)
    chat = Rect(mx, content_top, side_w, content_bottom - content_top)
    avatar = Rect(w * 0.344, h * 0.167, w * 0.312, content_bottom - h * 0.167)

    right_x = w - mx - side_w
    stack_h = content_bottom - content_top
    sys_h = stack_h * 0.28
    net_h = stack_h * 0.25
    diag_h = stack_h - sys_h - net_h - 2 * gap_y

    system_status = Rect(right_x, content_top, side_w, sys_h)
    network = Rect(right_x, system_status.bottom + gap_y, side_w, net_h)
    diagnostics = Rect(right_x, network.bottom + gap_y, side_w, max(diag_h, h * 0.18))

    return LayoutSpec(
        header=header,
        chat=chat,
        avatar=avatar,
        system_status=system_status,
        network=network,
        diagnostics=diagnostics,
        command_row1=command_row1,
        command_row2=command_row2,
        radar=radar,
        footer=footer,
    )


def layout_fits_canvas(spec: LayoutSpec, width: float = DESIGN_W, height: float = DESIGN_H) -> bool:
    """Return True when every HUD rect lies fully inside the canvas."""
    rects = [
        spec.header,
        spec.chat,
        spec.avatar,
        spec.system_status,
        spec.network,
        spec.diagnostics,
        spec.radar,
        spec.footer,
        *spec.command_row1,
        *spec.command_row2,
    ]
    for r in rects:
        if r.x < 0 or r.y < 0 or r.right > width or r.bottom > height:
            return False
    return True
