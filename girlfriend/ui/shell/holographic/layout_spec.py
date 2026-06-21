"""Relative coordinate map for the 1920×1080 holographic design canvas."""

from __future__ import annotations

from dataclasses import dataclass

DESIGN_W = 1920
DESIGN_H = 1080
ASPECT_RATIO = DESIGN_W / DESIGN_H  # 16:9

# Z-order layering for scene items and proxies
Z_BACKGROUND = 0
Z_HUD = 10
Z_COMMAND_DECK = 20
Z_LAYOUT_DEBUG = 99
Z_SCANLINE = 100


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


def clamp_rect(
    r: Rect,
    canvas_w: float,
    canvas_h: float,
    margin: float = 0.0,
) -> Rect:
    """Ensure rect lies fully inside the canvas, shrinking if necessary."""
    x = max(margin, r.x)
    y = max(margin, r.y)
    w = max(1.0, min(r.w, canvas_w - margin - x))
    h = max(1.0, min(r.h, canvas_h - margin - y))
    if x + w > canvas_w - margin:
        w = max(1.0, canvas_w - margin - x)
    if y + h > canvas_h - margin:
        h = max(1.0, canvas_h - margin - y)
    return Rect(x, y, w, h)


@dataclass(frozen=True)
class LayoutSpec:
    """HUD layout computed from fractional anchors — scales to any 16:9 canvas."""

    header: Rect
    chat: Rect
    data_stream: Rect
    avatar: Rect
    telemetry_globe: Rect
    system_status: Rect
    network: Rect
    diagnostics: Rect
    command_deck_base: Rect
    command_row1: tuple[Rect, ...]
    command_row2: tuple[Rect, ...]
    radar: Rect
    footer: Rect

    @classmethod
    def default(cls, width: float = DESIGN_W, height: float = DESIGN_H) -> "LayoutSpec":
        return build_layout(width, height)


def _clamp_spec(spec: LayoutSpec, w: float, h: float) -> LayoutSpec:
    """Apply clamp_rect to every slot in the spec."""
    margin = min(w, h) * 0.004
    return LayoutSpec(
        header=clamp_rect(spec.header, w, h, margin),
        chat=clamp_rect(spec.chat, w, h, margin),
        data_stream=clamp_rect(spec.data_stream, w, h, margin),
        avatar=clamp_rect(spec.avatar, w, h, margin),
        telemetry_globe=clamp_rect(spec.telemetry_globe, w, h, margin),
        system_status=clamp_rect(spec.system_status, w, h, margin),
        network=clamp_rect(spec.network, w, h, margin),
        diagnostics=clamp_rect(spec.diagnostics, w, h, margin),
        command_deck_base=clamp_rect(spec.command_deck_base, w, h, margin),
        command_row1=tuple(clamp_rect(r, w, h, margin) for r in spec.command_row1),
        command_row2=tuple(clamp_rect(r, w, h, margin) for r in spec.command_row2),
        radar=clamp_rect(spec.radar, w, h, margin),
        footer=clamp_rect(spec.footer, w, h, margin),
    )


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

    header = Rect(0, h * 0.018, w * 0.312, h * 0.102).centered_x(w)

    stack_h = content_bottom - content_top
    chat_h = stack_h * 0.62
    stream_h = stack_h - chat_h - gap_y
    chat = Rect(mx, content_top, side_w, chat_h)
    data_stream = Rect(mx, chat.bottom + gap_y, side_w, max(stream_h, h * 0.12))

    avatar_h = content_bottom - h * 0.167
    avatar = Rect(0, h * 0.167, w * 0.312, avatar_h).centered_x(w)

    right_x = w - mx - side_w
    globe_w = min(w * 0.20, max(right_x - avatar.right - gap_x * 2, w * 0.12))
    globe_h = min(h * 0.28, stack_h * 0.42)
    globe_x = avatar.right + gap_x
    globe_y = content_top + stack_h * 0.12
    telemetry_globe = Rect(globe_x, globe_y, globe_w, globe_h)

    sys_h = stack_h * 0.28
    net_h = stack_h * 0.25
    diag_h = stack_h - sys_h - net_h - 2 * gap_y

    system_status = Rect(right_x, content_top, side_w, sys_h)
    network = Rect(right_x, system_status.bottom + gap_y, side_w, net_h)
    diagnostics = Rect(right_x, network.bottom + gap_y, side_w, max(diag_h, h * 0.18))

    deck_pad = w * 0.006
    deck_x = min(r.x for r in command_row1) - deck_pad
    deck_y = cmd1_y - deck_pad
    deck_w = max(r.right for r in command_row1) - deck_x + deck_pad
    deck_h = (cmd2_y + cmd2_h) - deck_y + deck_pad
    command_deck_base = Rect(deck_x, deck_y, deck_w, deck_h)

    spec = LayoutSpec(
        header=header,
        chat=chat,
        data_stream=data_stream,
        avatar=avatar,
        telemetry_globe=telemetry_globe,
        system_status=system_status,
        network=network,
        diagnostics=diagnostics,
        command_deck_base=command_deck_base,
        command_row1=command_row1,
        command_row2=command_row2,
        radar=radar,
        footer=footer,
    )
    return _clamp_spec(spec, w, h)


def layout_fits_canvas(spec: LayoutSpec, width: float = DESIGN_W, height: float = DESIGN_H) -> bool:
    """Return True when every HUD rect lies fully inside the canvas."""
    rects = [
        spec.header,
        spec.chat,
        spec.data_stream,
        spec.avatar,
        spec.telemetry_globe,
        spec.system_status,
        spec.network,
        spec.diagnostics,
        spec.command_deck_base,
        spec.radar,
        spec.footer,
        *spec.command_row1,
        *spec.command_row2,
    ]
    for r in rects:
        if r.x < 0 or r.y < 0 or r.right > width or r.bottom > height:
            return False
    return True


def iter_layout_regions(spec: LayoutSpec) -> tuple[tuple[str, Rect], ...]:
    """Yield named layout regions for debug overlay rendering."""
    rows = (
        ("header", spec.header),
        ("chat", spec.chat),
        ("data_stream", spec.data_stream),
        ("avatar", spec.avatar),
        ("telemetry_globe", spec.telemetry_globe),
        ("system_status", spec.system_status),
        ("network", spec.network),
        ("diagnostics", spec.diagnostics),
        ("command_deck_base", spec.command_deck_base),
        ("radar", spec.radar),
        ("footer", spec.footer),
    )
    cmd_rows = (
        *((f"command_row1_{i}", r) for i, r in enumerate(spec.command_row1)),
        *((f"command_row2_{i}", r) for i, r in enumerate(spec.command_row2)),
    )
    return rows + cmd_rows
