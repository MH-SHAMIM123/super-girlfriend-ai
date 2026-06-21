"""Relative coordinate map for the 1920×1080 holographic design canvas."""

from __future__ import annotations

from dataclasses import dataclass

DESIGN_W = 1920
DESIGN_H = 1080
ASPECT_RATIO = DESIGN_W / DESIGN_H  # 16:9
COMPRESSION_FLOOR = 0.55
EDGE_MARGIN_PX = 20
LEFT_COL_X_FRAC = 0.05
SIDE_COL_W_FRAC = 0.17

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


def compute_compression(view_w: float, view_h: float) -> float:
    """Return 0..1 scale factor from viewport size vs design resolution."""
    if view_w <= 0 or view_h <= 0:
        return 1.0
    return min(1.0, view_w / DESIGN_W, view_h / DESIGN_H)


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


def rects_overlap(a: Rect, b: Rect, gap: float = 0.0) -> bool:
    """Return True when two rects intersect (optional minimum gap)."""
    return not (
        a.right + gap <= b.x
        or b.right + gap <= a.x
        or a.bottom + gap <= b.y
        or b.bottom + gap <= a.y
    )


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
    compression: float = 1.0

    @classmethod
    def default(
        cls,
        width: float = DESIGN_W,
        height: float = DESIGN_H,
        compression: float = 1.0,
    ) -> "LayoutSpec":
        return build_layout(width, height, compression=compression)


def _clamp_spec(spec: LayoutSpec, w: float, h: float) -> LayoutSpec:
    """Apply clamp_rect to every slot in the spec."""
    margin = max(EDGE_MARGIN_PX, min(w, h) * 0.004)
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
        compression=spec.compression,
    )


def _resolve_center_row(
    w: float,
    h: float,
    mx: float,
    side_w: float,
    gap_x: float,
    content_top: float,
    content_bottom: float,
    c: float,
) -> tuple[Rect, Rect, Rect]:
    """Flex solver: avatar | globe + radar in the band between left and right columns."""
    left_right = mx + side_w
    right_x = w - mx - side_w
    middle_start = left_right + gap_x
    middle_end = right_x - gap_x
    middle_band = max(1.0, middle_end - middle_start)

    avatar_share = 0.55
    inner_gap = gap_x
    usable = max(1.0, middle_band - inner_gap)
    avatar_w = max(80.0 * c, usable * avatar_share)
    globe_w = max(60.0 * c, usable - avatar_w)
    total = avatar_w + inner_gap + globe_w
    if total > middle_band:
        scale = middle_band / total
        avatar_w = max(60.0 * c, avatar_w * scale)
        globe_w = max(50.0 * c, middle_band - inner_gap - avatar_w)

    avatar_x = middle_start
    globe_x = avatar_x + avatar_w + inner_gap
    stack_h = content_bottom - content_top
    avatar_h = max(120.0 * c, content_bottom - h * 0.167)

    globe_y = content_top + stack_h * 0.12
    globe_col_available = max(1.0, content_bottom - globe_y)
    radar_h = min(h * 0.118 * c, globe_col_available * 0.32)
    radar_h = max(h * 0.07 * c, radar_h)
    globe_h = max(h * 0.14 * c, globe_col_available - radar_h - gap_x)
    radar_h = max(h * 0.07 * c, globe_col_available - globe_h - gap_x)

    avatar = Rect(avatar_x, h * 0.167, avatar_w, avatar_h)
    telemetry_globe = Rect(globe_x, globe_y, globe_w, globe_h)
    radar = Rect(globe_x, telemetry_globe.bottom + gap_x, globe_w, radar_h)
    return avatar, telemetry_globe, radar


def build_layout(
    width: float = DESIGN_W,
    height: float = DESIGN_H,
    compression: float = 1.0,
) -> LayoutSpec:
    """
    Build a 16:9 layout with bottom-anchored command deck and flex center row.

    ``compression`` (0.55–1.0) tightens margins and panel sizes for smaller viewports.
    """
    w, h = width, height
    c = max(COMPRESSION_FLOOR, min(1.0, compression))

    mx = max(EDGE_MARGIN_PX, w * LEFT_COL_X_FRAC)
    side_w = min(w * SIDE_COL_W_FRAC, (w - 2 * mx) * 0.42)
    gap_x = w * 0.021 * c
    gap_y = h * 0.008 * c
    bottom_pad = h * 0.012 * c

    footer_h = h * 0.046 * c
    cmd2_h = h * 0.051 * c
    cmd1_h = h * 0.056 * c
    btn1_w = w * 0.146 * c
    btn2_w = w * 0.135 * c

    footer = Rect(0, 0, w * 0.312 * c, footer_h).centered_x(w).anchored_bottom(h, bottom_pad)

    cmd2_bottom = bottom_pad + footer_h + gap_y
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

    deck_pad = w * 0.006 * c
    deck_x = min(r.x for r in command_row1) - deck_pad
    deck_y = cmd1_y - deck_pad
    deck_w = max(r.right for r in command_row1) - deck_x + deck_pad
    deck_h = (cmd2_y + cmd2_h) - deck_y + deck_pad
    command_deck_base = Rect(deck_x, deck_y, deck_w, deck_h)

    content_top = h * 0.139
    content_bottom = deck_y - gap_y

    header = Rect(0, h * 0.018, w * 0.312 * c, h * 0.102 * c).centered_x(w)

    stack_h = content_bottom - content_top
    chat_h = stack_h * 0.62
    stream_h = stack_h - chat_h - gap_y
    chat = Rect(mx, content_top, side_w, chat_h)
    data_stream = Rect(mx, chat.bottom + gap_y, side_w, max(stream_h, h * 0.12 * c))

    avatar, telemetry_globe, radar = _resolve_center_row(
        w, h, mx, side_w, gap_x, content_top, content_bottom, c
    )

    right_x = w - mx - side_w
    sys_h = stack_h * 0.28
    net_h = stack_h * 0.25
    diag_h = stack_h - sys_h - net_h - 2 * gap_y

    system_status = Rect(right_x, content_top, side_w, sys_h)
    network = Rect(right_x, system_status.bottom + gap_y, side_w, net_h)
    diagnostics = Rect(right_x, network.bottom + gap_y, side_w, max(diag_h, h * 0.18 * c))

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
        compression=c,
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


def validate_layout(spec: LayoutSpec, width: float = DESIGN_W, height: float = DESIGN_H) -> list[str]:
    """Return human-readable violations for bounds and horizontal overlap."""
    issues: list[str] = []
    if not layout_fits_canvas(spec, width, height):
        issues.append("one or more rects exceed canvas bounds")

    gap = min(width, height) * 0.002
    pairs = (
        ("chat", spec.chat, "avatar", spec.avatar),
        ("chat", spec.chat, "telemetry_globe", spec.telemetry_globe),
        ("avatar", spec.avatar, "telemetry_globe", spec.telemetry_globe),
        ("telemetry_globe", spec.telemetry_globe, "system_status", spec.system_status),
        ("avatar", spec.avatar, "system_status", spec.system_status),
    )
    for name_a, rect_a, name_b, rect_b in pairs:
        if rects_overlap(rect_a, rect_b, gap=gap):
            issues.append(f"{name_a} overlaps {name_b}")

    if spec.avatar.right + gap > spec.telemetry_globe.x:
        pass  # covered by overlap check
    elif spec.telemetry_globe.right + gap > spec.system_status.x:
        issues.append("telemetry_globe extends into right stack column")

    if spec.chat.right + gap > spec.avatar.x:
        issues.append("chat column overlaps avatar")

    if rects_overlap(spec.telemetry_globe, spec.radar, gap=gap):
        issues.append("telemetry_globe overlaps radar")
    if abs(spec.radar.x - spec.telemetry_globe.x) > 1.0:
        issues.append("radar not aligned with telemetry_globe column")
    if abs(spec.radar.w - spec.telemetry_globe.w) > 1.0:
        issues.append("radar width mismatches telemetry_globe")
    if spec.radar.y + gap < spec.telemetry_globe.bottom:
        issues.append("radar not placed below telemetry_globe")
    if rects_overlap(spec.radar, spec.command_deck_base, gap=gap):
        issues.append("radar overlaps command deck")

    return issues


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
