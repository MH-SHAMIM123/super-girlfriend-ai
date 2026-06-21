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
UNIFIED_COMMAND_COUNT = 9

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
        y = canvas_h - bottom_margin - self.h
        return Rect(self.x, y, self.w, self.h)

    def centered_x(self, canvas_w: float) -> "Rect":
        return Rect((canvas_w - self.w) / 2.0, self.y, self.w, self.h)


def compute_compression(view_w: float, view_h: float) -> float:
    if view_w <= 0 or view_h <= 0:
        return 1.0
    return min(1.0, view_w / DESIGN_W, view_h / DESIGN_H)


def clamp_rect(
    r: Rect,
    canvas_w: float,
    canvas_h: float,
    margin: float = 0.0,
) -> Rect:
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
    return not (
        a.right + gap <= b.x
        or b.right + gap <= a.x
        or a.bottom + gap <= b.y
        or b.bottom + gap <= a.y
    )


@dataclass(frozen=True)
class LayoutSpec:
    header: Rect
    header_logo: Rect
    header_live: Rect
    chat: Rect
    data_stream: Rect
    avatar: Rect
    avatar_status: Rect
    telemetry_globe: Rect
    radar: Rect
    system_status: Rect
    network: Rect
    diagnostics: Rect
    command_deck_base: Rect
    command_row_unified: tuple[Rect, ...]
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
    margin = max(EDGE_MARGIN_PX, min(w, h) * 0.004)
    return LayoutSpec(
        header=clamp_rect(spec.header, w, h, margin),
        header_logo=clamp_rect(spec.header_logo, w, h, margin),
        header_live=clamp_rect(spec.header_live, w, h, margin),
        chat=clamp_rect(spec.chat, w, h, margin),
        data_stream=clamp_rect(spec.data_stream, w, h, margin),
        avatar=clamp_rect(spec.avatar, w, h, margin),
        avatar_status=clamp_rect(spec.avatar_status, w, h, margin),
        telemetry_globe=clamp_rect(spec.telemetry_globe, w, h, margin),
        radar=clamp_rect(spec.radar, w, h, margin),
        system_status=clamp_rect(spec.system_status, w, h, margin),
        network=clamp_rect(spec.network, w, h, margin),
        diagnostics=clamp_rect(spec.diagnostics, w, h, margin),
        command_deck_base=clamp_rect(spec.command_deck_base, w, h, margin),
        command_row_unified=tuple(clamp_rect(r, w, h, margin) for r in spec.command_row_unified),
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
) -> tuple[Rect, Rect, Rect, Rect]:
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
    avatar_h = max(120.0 * c, content_bottom - h * 0.167 - h * 0.04)

    globe_y = content_top + stack_h * 0.10
    globe_col_available = max(1.0, content_bottom - globe_y)
    radar_h = min(h * 0.115 * c, globe_col_available * 0.34)
    radar_h = max(h * 0.07 * c, radar_h)
    globe_h = max(h * 0.14 * c, globe_col_available - radar_h - gap_x)
    radar_h = max(h * 0.07 * c, globe_col_available - globe_h - gap_x)

    status_h = h * 0.038 * c
    avatar = Rect(avatar_x, h * 0.155, avatar_w, avatar_h - status_h - gap_x)
    avatar_status = Rect(avatar_x, avatar.bottom + gap_x * 0.5, avatar_w, status_h)
    telemetry_globe = Rect(globe_x, globe_y, globe_w, globe_h)
    radar = Rect(globe_x, telemetry_globe.bottom + gap_x, globe_w, radar_h)
    return avatar, avatar_status, telemetry_globe, radar


def build_layout(
    width: float = DESIGN_W,
    height: float = DESIGN_H,
    compression: float = 1.0,
) -> LayoutSpec:
    w, h = width, height
    c = max(COMPRESSION_FLOOR, min(1.0, compression))

    mx = max(EDGE_MARGIN_PX, w * LEFT_COL_X_FRAC)
    side_w = min(w * SIDE_COL_W_FRAC, (w - 2 * mx) * 0.42)
    gap_x = w * 0.012 * c
    gap_y = h * 0.008 * c
    bottom_pad = h * 0.012 * c

    btn_h = h * 0.052 * c
    bar_y = h - bottom_pad - btn_h
    inner_w = w - 2 * mx
    btn_w = max(80.0 * c, (inner_w - (UNIFIED_COMMAND_COUNT - 1) * gap_x) / UNIFIED_COMMAND_COUNT)
    command_row_unified = tuple(
        Rect(mx + i * (btn_w + gap_x), bar_y, btn_w, btn_h) for i in range(UNIFIED_COMMAND_COUNT)
    )

    deck_pad = w * 0.005 * c
    deck_x = mx - deck_pad
    deck_y = bar_y - deck_pad
    deck_w = inner_w + 2 * deck_pad
    deck_h = btn_h + 2 * deck_pad
    command_deck_base = Rect(deck_x, deck_y, deck_w, deck_h)

    content_top = h * 0.118
    content_bottom = deck_y - gap_y

    header = Rect(0, h * 0.014, w * 0.36 * c, h * 0.095 * c).centered_x(w)
    header_logo = Rect(mx, h * 0.016, w * 0.22 * c, h * 0.055 * c)
    header_live = Rect(w - mx - w * 0.14 * c, h * 0.018, w * 0.14 * c, h * 0.042 * c)

    stack_h = content_bottom - content_top
    chat_h = stack_h * 0.60
    stream_h = stack_h - chat_h - gap_y
    chat = Rect(mx, content_top, side_w, chat_h)
    data_stream = Rect(mx, chat.bottom + gap_y, side_w, max(stream_h, h * 0.12 * c))

    avatar, avatar_status, telemetry_globe, radar = _resolve_center_row(
        w, h, mx, side_w, gap_x, content_top, content_bottom, c
    )

    right_x = w - mx - side_w
    sys_h = stack_h * 0.30
    net_h = stack_h * 0.24
    diag_h = stack_h - sys_h - net_h - 2 * gap_y

    system_status = Rect(right_x, content_top, side_w, sys_h)
    network = Rect(right_x, system_status.bottom + gap_y, side_w, net_h)
    diagnostics = Rect(right_x, network.bottom + gap_y, side_w, max(diag_h, h * 0.16 * c))

    spec = LayoutSpec(
        header=header,
        header_logo=header_logo,
        header_live=header_live,
        chat=chat,
        data_stream=data_stream,
        avatar=avatar,
        avatar_status=avatar_status,
        telemetry_globe=telemetry_globe,
        radar=radar,
        system_status=system_status,
        network=network,
        diagnostics=diagnostics,
        command_deck_base=command_deck_base,
        command_row_unified=command_row_unified,
        compression=c,
    )
    return _clamp_spec(spec, w, h)


def layout_fits_canvas(spec: LayoutSpec, width: float = DESIGN_W, height: float = DESIGN_H) -> bool:
    rects = [
        spec.header,
        spec.header_logo,
        spec.header_live,
        spec.chat,
        spec.data_stream,
        spec.avatar,
        spec.avatar_status,
        spec.telemetry_globe,
        spec.radar,
        spec.system_status,
        spec.network,
        spec.diagnostics,
        spec.command_deck_base,
        *spec.command_row_unified,
    ]
    for r in rects:
        if r.x < 0 or r.y < 0 or r.right > width or r.bottom > height:
            return False
    return True


def validate_layout(spec: LayoutSpec, width: float = DESIGN_W, height: float = DESIGN_H) -> list[str]:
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

    if spec.telemetry_globe.right + gap > spec.system_status.x:
        issues.append("telemetry_globe extends into right stack column")
    if rects_overlap(spec.telemetry_globe, spec.radar, gap=gap):
        issues.append("telemetry_globe overlaps radar")
    if abs(spec.radar.x - spec.telemetry_globe.x) > 1.0:
        issues.append("radar not aligned with telemetry_globe column")
    if rects_overlap(spec.radar, spec.command_deck_base, gap=gap):
        issues.append("radar overlaps command deck")

    return issues


def iter_layout_regions(spec: LayoutSpec) -> tuple[tuple[str, Rect], ...]:
    rows = (
        ("header", spec.header),
        ("header_logo", spec.header_logo),
        ("header_live", spec.header_live),
        ("chat", spec.chat),
        ("data_stream", spec.data_stream),
        ("avatar", spec.avatar),
        ("avatar_status", spec.avatar_status),
        ("telemetry_globe", spec.telemetry_globe),
        ("radar", spec.radar),
        ("system_status", spec.system_status),
        ("network", spec.network),
        ("diagnostics", spec.diagnostics),
        ("command_deck_base", spec.command_deck_base),
    )
    cmd_rows = tuple(
        (f"command_unified_{i}", r) for i, r in enumerate(spec.command_row_unified)
    )
    return rows + cmd_rows
