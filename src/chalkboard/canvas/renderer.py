# SPDX-License-Identifier: GPL-3.0-or-later
"""Cairo + Pango scene renderer for shapes, selection overlays, and grid."""

from collections import OrderedDict
import io
import math

import cairo

try:
    import gi

    gi.require_version('Pango', '1.0')
    gi.require_version('PangoCairo', '1.0')
    from gi.repository import Pango, PangoCairo

    _HAS_PANGO = True
except Exception:
    _HAS_PANGO = False

from ..core.camera import Camera
from ..core.freehand import (
    has_variable_pressure,
    pressure_stroke_width,
    smooth_midpoint_curves,
)
from ..core.geometry import arrow_control_point, arrow_midpoint, combined_bounds, shape_center
from ..core.hit_test import (
    HANDLE_NAMES,
    ROTATE_HANDLE,
    bend_handle_position,
    selection_handles,
    table_add_field_rect,
)
from ..core.rough import (
    sketchy_cylinder_paths,
    sketchy_diamond_paths,
    sketchy_ellipse_paths,
    sketchy_line_paths,
    sketchy_rect_paths,
)
from ..core.interaction import SHAPE_TEXT_PADDING, compute_shape_text_height, shape_text_font_size
from ..core.shape import (
    TABLE_DEFAULT_TITLE,
    TABLE_HEADER_H,
    TABLE_ROW_H,
    Shape,
    ShapeType,
)
from ..core.style import (
    DEFAULT_DARK_STROKE_HEX,
    DEFAULT_FONT_FAMILY,
    DEFAULT_LIGHT_STROKE_HEXES,
    DEFAULT_STROKE,
    FALLBACK_ACCENT_RGBA,
    FONT_FAMILY_TO_PANGO,
    StrokeStyle,
    effective_text_align,
    normalize_font_family,
    parse_hex_color,
)
from .fonts import ensure_bundled_fonts
from .grid import draw_grid

ensure_bundled_fonts()

_DEFAULT_DARK_STROKE = parse_hex_color(DEFAULT_DARK_STROKE_HEX) or (0.94, 0.94, 0.95, 1.0)
_DEFAULT_LIGHT_STROKE = parse_hex_color(DEFAULT_STROKE) or (0.133, 0.133, 0.133, 1.0)
_DEFAULT_LIGHT_HEX = DEFAULT_LIGHT_STROKE_HEXES
_DEFAULT_DARK_HEX = DEFAULT_DARK_STROKE_HEX.lower()
_SELECTION_COLOR = FALLBACK_ACCENT_RGBA
_SELECTION_FILL = (*FALLBACK_ACCENT_RGBA[:3], 0.12)
_BIND_PREVIEW_COLOR = (*FALLBACK_ACCENT_RGBA[:3], 0.85)
_SNAP_GUIDE_COLOR = (0.902, 0.224, 0.424, 0.90)  # Crisp rose/coral guide
_LOCKED_COLOR = (0.60, 0.60, 0.62, 0.90)
_HANDLE_SIZE_PX = 8.0


def _resolve_stroke_rgba(color: str | None, dark: bool) -> tuple[float, float, float, float] | None:
    if color is not None:
        low = color.strip().lower()
        if dark and low in _DEFAULT_LIGHT_HEX:
            return _DEFAULT_DARK_STROKE
        if not dark and low == _DEFAULT_DARK_HEX:
            return _DEFAULT_LIGHT_STROKE
    return parse_hex_color(color)


def _apply_stroke_style(cr: cairo.Context, stroke_style: StrokeStyle, stroke_width: float) -> None:
    w = max(1.0, stroke_width)
    if stroke_style == StrokeStyle.DASHED:
        cr.set_dash([w * 4.0, w * 2.5])
    elif stroke_style == StrokeStyle.DOTTED:
        cr.set_dash([0.01, w * 2.2])
    else:
        cr.set_dash([])


def _draw_arrowhead(
    cr: cairo.Context,
    tip_x: float,
    tip_y: float,
    from_x: float,
    from_y: float,
    stroke_width: float,
) -> None:
    angle = math.atan2(tip_y - from_y, tip_x - from_x)
    length = max(10.0, stroke_width * 4.2)
    spread = math.radians(27.0)
    ax = tip_x - length * math.cos(angle - spread)
    ay = tip_y - length * math.sin(angle - spread)
    bx = tip_x - length * math.cos(angle + spread)
    by = tip_y - length * math.sin(angle + spread)
    cr.set_dash([])
    cr.move_to(ax, ay)
    cr.line_to(tip_x, tip_y)
    cr.line_to(bx, by)
    cr.stroke()


def _stroke_polylines(
    cr: cairo.Context,
    paths: list[list[tuple[float, float]]],
    *,
    stroke_rgba: tuple[float, float, float, float] | None = None,
    opacity: float = 1.0,
    stroke_width: float | None = None,
) -> None:
    """Stroke hand-drawn paths using smooth quadratic midpoint curves.

    Alternate passes (the secondary sketch stroke) are drawn slightly softer
    and thinner to mimic real ink/pencil double-pass sketching.
    """
    base_w = stroke_width if stroke_width is not None else cr.get_line_width()
    if stroke_rgba is not None:
        r, g, b, a = stroke_rgba
        cr.set_source_rgba(r, g, b, a * opacity)
    cr.set_line_width(base_w)
    for pts in paths:
        if len(pts) < 2:
            continue
        cr.new_path()
        cr.move_to(*pts[0])
        if len(pts) >= 3:
            cur_x, cur_y = pts[0]
            for (cx, cy), (ex, ey) in smooth_midpoint_curves(pts):
                _quad_to_cubic(cr, cur_x, cur_y, cx, cy, ex, ey)
                cur_x, cur_y = ex, ey
        else:
            cr.line_to(*pts[1])
        cr.stroke()


def _quad_to_cubic(
    cr: cairo.Context,
    x0: float,
    y0: float,
    cx: float,
    cy: float,
    x1: float,
    y1: float,
) -> None:
    c1x = x0 + (2.0 / 3.0) * (cx - x0)
    c1y = y0 + (2.0 / 3.0) * (cy - y0)
    c2x = x1 + (2.0 / 3.0) * (cx - x1)
    c2y = y1 + (2.0 / 3.0) * (cy - y1)
    cr.curve_to(c1x, c1y, c2x, c2y, x1, y1)


def _draw_freehand(
    cr: cairo.Context,
    shape: Shape,
    stroke_rgba: tuple[float, float, float, float],
    opacity: float,
) -> None:
    pts = shape.world_points()
    if len(pts) < 2:
        return
    r, g, b, a = stroke_rgba
    eff_alpha = a * opacity * (0.38 if shape.is_highlighter else 1.0)
    base_w = max(14.0, shape.style.stroke_width * 5.0) if shape.is_highlighter else shape.style.stroke_width

    if (
        not shape.is_highlighter
        and len(shape.pressures) == len(pts)
        and has_variable_pressure(shape.pressures)
    ):
        cr.set_dash([])
        cr.set_source_rgba(r, g, b, eff_alpha)
        for i in range(len(pts) - 1):
            p = (shape.pressures[i] + shape.pressures[i + 1]) / 2.0
            cr.set_line_width(pressure_stroke_width(base_w, p))
            cr.move_to(*pts[i])
            cr.line_to(*pts[i + 1])
            cr.stroke()
        return

    cr.set_source_rgba(r, g, b, eff_alpha)
    cr.set_line_width(base_w)
    if shape.is_highlighter:
        cr.set_dash([])
    cr.move_to(*pts[0])
    cur_x, cur_y = pts[0]
    for (cx, cy), (ex, ey) in smooth_midpoint_curves(pts):
        _quad_to_cubic(cr, cur_x, cur_y, cx, cy, ex, ey)
        cur_x, cur_y = ex, ey
    cr.stroke()


def _pango_alignment(align: str):
    if align == 'left':
        return Pango.Alignment.LEFT
    if align == 'right':
        return Pango.Alignment.RIGHT
    return Pango.Alignment.CENTER


def _make_pango_font_desc(font_family: str, font_size: float):
    desc = Pango.FontDescription()
    desc.set_family(FONT_FAMILY_TO_PANGO.get(normalize_font_family(font_family), 'Sans'))
    desc.set_size(max(1, int(round(font_size * Pango.SCALE))))
    return desc


def _create_measure_layout(
    text: str,
    font_size: float,
    font_family: str = DEFAULT_FONT_FAMILY,
    *,
    width: float | None = None,
    align: str = 'center',
):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1)
    cr = cairo.Context(surf)
    layout = PangoCairo.create_layout(cr)
    layout.set_font_description(_make_pango_font_desc(font_family, font_size))
    if width is not None:
        layout.set_width(int(max(20.0, width) * Pango.SCALE))
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
    layout.set_alignment(_pango_alignment(align))
    layout.set_text(text, -1)
    return layout


def measure_wrapped_text_height(
    text: str,
    max_width: float,
    font_size: float,
    font_family: str = DEFAULT_FONT_FAMILY,
    align: str = 'center',
) -> float:
    """Measure wrapped ``text`` height in world units using Pango."""
    if not text:
        return 0.0
    if _HAS_PANGO:
        layout = _create_measure_layout(
            text,
            font_size,
            font_family,
            width=max_width,
            align=align,
        )
        _ink, logical = layout.get_pixel_extents()
        return float(logical.height)
    # Fallback only when Pango is unavailable in the environment
    return float(len(text.split('\n')) * font_size * 1.38)


def measure_shape_text_height(
    shape: Shape,
    text: str,
    padding: float = SHAPE_TEXT_PADDING,
) -> float:
    """Measure wrapped ``text`` with Pango and return the needed signed box height."""
    if not text:
        return shape.height
    font_size = shape_text_font_size(shape)
    inner_w = max(20.0, abs(shape.width) - padding * 2.0)
    align = effective_text_align(shape.type.value, shape.text_align)
    measured = measure_wrapped_text_height(
        text,
        inner_w,
        font_size,
        shape.font_family,
        align,
    )
    return compute_shape_text_height(
        shape,
        text,
        padding=padding,
        measured_text_height=measured,
    )


def measure_text_shape_size(
    text: str,
    font_size: float,
    font_family: str = DEFAULT_FONT_FAMILY,
    *,
    max_width: float | None = None,
) -> tuple[float, float]:
    """Measure standalone text shape bounds ``(width, height)`` using Pango."""
    if not text:
        return (24.0, font_size * 1.4)
    if _HAS_PANGO:
        layout = _create_measure_layout(
            text,
            font_size,
            font_family,
            width=max_width,
            align='left',
        )
        _ink, logical = layout.get_pixel_extents()
        w = max(24.0, float(max_width) if max_width is not None else float(logical.width))
        return (w, max(font_size * 1.4, float(logical.height)))
    lines = text.splitlines() or [text]
    return (
        max(24.0, max((len(line) for line in lines), default=1) * font_size * 0.6),
        max(font_size * 1.4, len(lines) * font_size * 1.35),
    )


def wrap_text_lines_pango(
    text: str,
    max_width: float,
    font_size: float,
    font_family: str = DEFAULT_FONT_FAMILY,
    align: str = 'center',
) -> list[str]:
    """Return the exact wrapped line strings computed by Pango."""
    if not text:
        return []
    if not _HAS_PANGO:
        return text.split('\n')
    layout = _create_measure_layout(text, font_size, font_family, width=max_width, align=align)
    raw = text.encode('utf-8')
    lines: list[str] = []
    for i in range(layout.get_line_count()):
        line = layout.get_line_readonly(i)
        chunk = raw[line.start_index : line.start_index + line.length].decode('utf-8', errors='replace')
        lines.append(chunk)
    return lines


def _draw_text(
    cr: cairo.Context,
    shape: Shape,
    stroke_rgba: tuple[float, float, float, float] | None,
    opacity: float,
) -> None:
    if not shape.text or stroke_rgba is None:
        return
    r, g, b, a = stroke_rgba
    cr.set_source_rgba(r, g, b, a * opacity)
    align = effective_text_align(shape.type.value, shape.text_align)

    if _HAS_PANGO:
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(_make_pango_font_desc(shape.font_family, shape.font_size))
        layout.set_alignment(_pango_alignment(align))
        layout.set_text(shape.text, -1)
        _ink, logical = layout.get_pixel_extents()
        if shape.width > 0.0:
            if shape.width < logical.width - 1.0:
                layout.set_width(int(max(20.0, shape.width) * Pango.SCALE))
                layout.set_wrap(Pango.WrapMode.WORD_CHAR)
            elif shape.width > logical.width:
                layout.set_width(int(shape.width * Pango.SCALE))
        cr.move_to(shape.x, shape.y)
        PangoCairo.show_layout(cr, layout)
    else:
        cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(shape.font_size)
        for idx, line in enumerate(shape.text.splitlines()):
            cr.move_to(shape.x, shape.y + shape.font_size * (idx + 1))
            cr.show_text(line)


def _draw_wrapped_shape_text(
    cr: cairo.Context,
    shape: Shape,
    x: float,
    y: float,
    w: float,
    h: float,
    stroke_rgba: tuple[float, float, float, float] | None,
    opacity: float,
) -> None:
    if not shape.text or stroke_rgba is None:
        return
    pad = SHAPE_TEXT_PADDING
    max_w = max(20.0, w - pad * 2.0)
    r, g, b, a = stroke_rgba
    cr.set_source_rgba(r, g, b, a * opacity)
    font_size = shape_text_font_size(shape)
    align = effective_text_align(shape.type.value, shape.text_align)

    if _HAS_PANGO:
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(_make_pango_font_desc(shape.font_family, font_size))
        layout.set_width(int(max_w * Pango.SCALE))
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        layout.set_alignment(_pango_alignment(align))
        layout.set_text(shape.text, -1)
        _ink, logical = layout.get_pixel_extents()
        tx = x + pad
        ty = y + (h - logical.height) / 2.0
        cr.move_to(tx, ty)
        PangoCairo.show_layout(cr, layout)
    else:
        cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(font_size)
        ext = cr.text_extents(shape.text)
        cr.move_to(x + (w - ext.width) / 2.0, y + (h + ext.height) / 2.0)
        cr.show_text(shape.text)


def _rounded_rect_path(cr: cairo.Context, x: float, y: float, w: float, h: float, radius: float) -> None:
    rad = max(0.0, min(radius, w / 2.0, h / 2.0))
    if rad <= 0.0:
        cr.rectangle(x, y, w, h)
        return
    cr.new_sub_path()
    cr.arc(x + w - rad, y + rad, rad, -math.pi / 2.0, 0.0)
    cr.arc(x + w - rad, y + h - rad, rad, 0.0, math.pi / 2.0)
    cr.arc(x + rad, y + h - rad, rad, math.pi / 2.0, math.pi)
    cr.arc(x + rad, y + rad, rad, math.pi, 3.0 * math.pi / 2.0)
    cr.close_path()


def _rounded_polygon_path(
    cr: cairo.Context,
    points: list[tuple[float, float]],
    radius: float,
) -> None:
    n = len(points)
    if n < 3 or radius <= 0.0:
        if points:
            cr.move_to(*points[0])
            for pt in points[1:]:
                cr.line_to(*pt)
            cr.close_path()
        return

    corners: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]] = []
    for i in range(n):
        prev_pt = points[(i - 1) % n]
        cur_pt = points[i]
        next_pt = points[(i + 1) % n]
        v1x, v1y = prev_pt[0] - cur_pt[0], prev_pt[1] - cur_pt[1]
        v2x, v2y = next_pt[0] - cur_pt[0], next_pt[1] - cur_pt[1]
        len1 = math.hypot(v1x, v1y)
        len2 = math.hypot(v2x, v2y)
        if len1 <= 1e-6 or len2 <= 1e-6:
            corners.append((cur_pt, cur_pt, cur_pt))
            continue
        r = min(radius, len1 * 0.25, len2 * 0.25)
        p_in = (cur_pt[0] + v1x / len1 * r, cur_pt[1] + v1y / len1 * r)
        p_out = (cur_pt[0] + v2x / len2 * r, cur_pt[1] + v2y / len2 * r)
        corners.append((p_in, cur_pt, p_out))

    cr.new_path()
    cr.move_to(*corners[0][0])
    for p_in, ctrl, p_out in corners:
        cr.line_to(*p_in)
        _quad_to_cubic(cr, p_in[0], p_in[1], ctrl[0], ctrl[1], p_out[0], p_out[1])
    cr.close_path()


def _arrow_label_pill_rect(
    shape: Shape,
    text: str,
) -> tuple[float, float, float, float, float, float, float, float] | None:
    """Return ``(mx, my, tw, th, bx, by, bw, bh)`` for a line/arrow label cutout."""
    if not text:
        return None
    mx, my = arrow_midpoint(
        shape.x,
        shape.y,
        shape.x + shape.width,
        shape.y + shape.height,
        shape.curve_offset,
    )
    font_size = shape_text_font_size(shape)
    align = effective_text_align(shape.type.value, shape.text_align)
    if _HAS_PANGO:
        layout = _create_measure_layout(text, font_size, shape.font_family, width=None, align=align)
        _ink, logical = layout.get_pixel_extents()
        tw, th = float(logical.width), float(logical.height)
    else:
        lines = text.split('\n')
        tw = max((len(l) for l in lines), default=1) * font_size * 0.6
        th = len(lines) * font_size * 1.35
    pad_x, pad_y = 8.0, 4.0
    bw = tw + pad_x * 2.0
    bh = th + pad_y * 2.0
    return (mx, my, tw, th, mx - bw / 2.0, my - bh / 2.0, bw, bh)


def _draw_arrow_label(
    cr: cairo.Context,
    shape: Shape,
    stroke_rgba: tuple[float, float, float, float] | None,
    *,
    dark: bool,
    opacity: float,
) -> None:
    del dark  # Grid remains visible through the stroke cutout; no opaque box needed.
    if not shape.text or stroke_rgba is None:
        return
    mx, my = arrow_midpoint(
        shape.x,
        shape.y,
        shape.x + shape.width,
        shape.y + shape.height,
        shape.curve_offset,
    )
    font_size = shape_text_font_size(shape)
    align = effective_text_align(shape.type.value, shape.text_align)
    if _HAS_PANGO:
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(_make_pango_font_desc(shape.font_family, font_size))
        layout.set_alignment(_pango_alignment(align))
        layout.set_text(shape.text, -1)
        _ink, logical = layout.get_pixel_extents()
        tw, th = float(logical.width), float(logical.height)
        r, g, b, a = stroke_rgba
        cr.set_source_rgba(r, g, b, a * opacity)
        cr.move_to(mx - tw / 2.0, my - th / 2.0)
        PangoCairo.show_layout(cr, layout)


_IMAGE_SURFACE_CACHE: dict[str, cairo.ImageSurface] = {}


def _get_image_surface(asset_id: str | None, assets: dict[str, bytes] | None) -> cairo.ImageSurface | None:
    if not asset_id or not assets:
        return None
    cached = _IMAGE_SURFACE_CACHE.get(asset_id)
    if cached is not None:
        return cached
    raw = assets.get(asset_id)
    if not raw:
        return None
    try:
        surf = cairo.ImageSurface.create_from_png(io.BytesIO(raw))
    except Exception:
        return None
    if len(_IMAGE_SURFACE_CACHE) > 256:
        _IMAGE_SURFACE_CACHE.clear()
    _IMAGE_SURFACE_CACHE[asset_id] = surf
    return surf


def draw_shape(
    cr: cairo.Context,
    shape: Shape,
    *,
    dark: bool = False,
    alpha_multiplier: float = 1.0,
    assets: dict[str, bytes] | None = None,
    skip_text: bool = False,
    label_cutout_text: str | None = None,
    corner_radius: float = 8.0,
) -> None:
    """Draw a single shape in world coordinates onto ``cr``."""
    opacity = shape.style.opacity * alpha_multiplier
    if opacity <= 0.0:
        return

    fill_rgba = parse_hex_color(shape.style.fill)
    stroke_rgba = _resolve_stroke_rgba(shape.style.stroke, dark)

    cr.save()
    if shape.rotation != 0.0:
        cx, cy = shape_center(shape)
        cr.translate(cx, cy)
        cr.rotate(shape.rotation)
        cr.translate(-cx, -cy)

    cr.set_line_width(shape.style.stroke_width)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    _apply_stroke_style(cr, shape.style.stroke_style, shape.style.stroke_width)

    if shape.type == ShapeType.TEXT:
        if not skip_text:
            _draw_text(cr, shape, stroke_rgba, opacity)
        cr.restore()
        return

    if shape.type in (ShapeType.LINE, ShapeType.ARROW):
        x1, y1 = shape.x, shape.y
        x2, y2 = shape.x + shape.width, shape.y + shape.height
        cutout_text = shape.text if label_cutout_text is None else label_cutout_text
        if stroke_rgba is not None and shape.style.stroke_width > 0:
            cr.save()
            pill = _arrow_label_pill_rect(shape, cutout_text)
            if pill is not None:
                _mx, _my, _tw, _th, bx, by, bw, bh = pill
                # Punch a transparent cutout out of the line stroke only so the grid shows through.
                gx1, gy1, gx2, gy2 = shape.bounding_box()
                pad = 64.0
                ox = min(gx1, bx) - pad
                oy = min(gy1, by) - pad
                ow = max(gx2, bx + bw) + pad - ox
                oh = max(gy2, by + bh) + pad - oy
                cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
                cr.new_path()
                cr.rectangle(ox, oy, ow, oh)
                _rounded_rect_path(cr, bx, by, bw, bh, min(6.0, bh / 2.0))
                cr.clip()
                cr.new_path()
            r, g, b, a = stroke_rgba
            cr.set_source_rgba(r, g, b, a * opacity)
            cr.move_to(x1, y1)
            if shape.curve_offset != 0.0:
                cx, cy = arrow_control_point(x1, y1, x2, y2, shape.curve_offset)
                _quad_to_cubic(cr, x1, y1, cx, cy, x2, y2)
                cr.stroke()
                from_end = (cx, cy)
                from_start = (cx, cy)
            elif shape.style.rough:
                _stroke_polylines(
                    cr,
                    sketchy_line_paths(x1, y1, x2, y2, shape.seed),
                    stroke_rgba=stroke_rgba,
                    opacity=opacity,
                    stroke_width=shape.style.stroke_width,
                )
                from_end = (x1, y1)
                from_start = (x2, y2)
            else:
                cr.line_to(x2, y2)
                cr.stroke()
                from_end = (x1, y1)
                from_start = (x2, y2)
            seg_len = math.hypot(x2 - x1, y2 - y1)
            if seg_len >= 10.0:
                if shape.end_arrow == 'arrow':
                    _draw_arrowhead(cr, x2, y2, from_end[0], from_end[1], shape.style.stroke_width)
                if shape.start_arrow == 'arrow':
                    _draw_arrowhead(cr, x1, y1, from_start[0], from_start[1], shape.style.stroke_width)
            cr.restore()
        if shape.text and not skip_text:
            _draw_arrow_label(cr, shape, stroke_rgba, dark=dark, opacity=opacity)
        cr.restore()
        return

    if shape.type == ShapeType.FREEHAND:
        if stroke_rgba is not None and shape.style.stroke_width > 0:
            _draw_freehand(cr, shape, stroke_rgba, opacity)
        cr.restore()
        return

    min_x, min_y, max_x, max_y = shape.normalized_bounds()
    w = max_x - min_x
    h = max_y - min_y
    if w <= 0.0 and h <= 0.0:
        cr.restore()
        return

    if shape.type == ShapeType.IMAGE:
        surf = _get_image_surface(shape.asset_id, assets)
        if surf is not None and surf.get_width() > 0 and surf.get_height() > 0:
            cr.save()
            cr.translate(min_x, min_y)
            cr.scale(w / surf.get_width(), h / surf.get_height())
            cr.set_source_surface(surf, 0.0, 0.0)
            cr.paint_with_alpha(opacity)
            cr.restore()
        else:
            cr.new_path()
            cr.rectangle(min_x, min_y, w, h)
            cr.set_source_rgba(0.5, 0.5, 0.5, 0.15 * opacity)
            cr.fill_preserve()
            cr.set_source_rgba(0.5, 0.5, 0.5, 0.5 * opacity)
            cr.set_line_width(1.5)
            cr.stroke()
        cr.restore()
        return

    if shape.type == ShapeType.TABLE:
        _draw_table(
            cr,
            shape,
            min_x,
            min_y,
            w,
            h,
            stroke_rgba,
            fill_rgba,
            dark=dark,
            opacity=opacity,
            corner_radius=corner_radius,
            skip_title=skip_text,
        )
        cr.restore()
        return

    _build_box_path(cr, shape.type, min_x, min_y, w, h, corner_radius=corner_radius)

    if shape.type == ShapeType.FRAME:
        # Subtle tinted backdrop + rounded frame + title caption
        bg = (1.0, 1.0, 1.0, 0.03 * opacity) if dark else (0.0, 0.0, 0.0, 0.025 * opacity)
        border = (1.0, 1.0, 1.0, 0.28 * opacity) if dark else (0.0, 0.0, 0.0, 0.28 * opacity)
        frame_r = min(corner_radius * 1.25, w * 0.2, h * 0.2)
        cr.new_path()
        _rounded_rect_path(cr, min_x, min_y, w, h, frame_r)
        cr.set_source_rgba(*bg)
        cr.fill_preserve()
        cr.set_source_rgba(*border)
        cr.set_line_width(1.5)
        cr.set_dash([])
        cr.stroke()

        if not skip_text:
            title = shape.text or 'Frame'
            label_color = (0.85, 0.85, 0.88, 0.85 * opacity) if dark else (0.25, 0.25, 0.28, 0.85 * opacity)
            cr.set_source_rgba(*label_color)
            if _HAS_PANGO:
                layout = PangoCairo.create_layout(cr)
                layout.set_font_description(Pango.FontDescription.from_string('Sans Bold 11'))
                layout.set_text(title, -1)
                _ink, logical = layout.get_pixel_extents()
                cr.move_to(min_x, min_y - float(logical.height) - 8.0)
                PangoCairo.show_layout(cr, layout)
        cr.restore()
        return

    if shape.type == ShapeType.NOTE:
        note_r = min(corner_radius * 0.75, w * 0.15, h * 0.15)
        # Soft drop shadow
        cr.new_path()
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.16 * opacity)
        _rounded_rect_path(cr, min_x + 3.0, min_y + 4.0, w, h, note_r)
        cr.fill()
        # Sticky note body
        note_fill = fill_rgba if fill_rgba is not None else (0.988, 0.945, 0.569, 1.0)
        _rounded_rect_path(cr, min_x, min_y, w, h, note_r)
        cr.set_source_rgba(note_fill[0], note_fill[1], note_fill[2], note_fill[3] * opacity)
        cr.fill_preserve()
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.15 * opacity)
        cr.set_line_width(1.0)
        cr.set_dash([])
        cr.stroke()
        if shape.text and not skip_text:
            _draw_wrapped_shape_text(cr, shape, min_x, min_y, w, h, (0.14, 0.14, 0.15, 1.0), opacity)
        cr.restore()
        return

    if fill_rgba is not None:
        r, g, b, a = fill_rgba
        cr.set_source_rgba(r, g, b, a * opacity)
        if stroke_rgba is not None and shape.style.stroke_width > 0:
            cr.fill_preserve()
        else:
            cr.fill()

    if stroke_rgba is not None and shape.style.stroke_width > 0:
        r, g, b, a = stroke_rgba
        cr.set_source_rgba(r, g, b, a * opacity)
        if shape.style.rough:
            cr.new_path()
            if shape.type == ShapeType.RECTANGLE:
                _stroke_polylines(
                    cr,
                    sketchy_rect_paths(min_x, min_y, w, h, shape.seed),
                    stroke_rgba=stroke_rgba,
                    opacity=opacity,
                    stroke_width=shape.style.stroke_width,
                )
            elif shape.type == ShapeType.ELLIPSE:
                _stroke_polylines(
                    cr,
                    sketchy_ellipse_paths(min_x + w / 2.0, min_y + h / 2.0, w / 2.0, h / 2.0, shape.seed),
                    stroke_rgba=stroke_rgba,
                    opacity=opacity,
                    stroke_width=shape.style.stroke_width,
                )
            elif shape.type == ShapeType.DIAMOND:
                _stroke_polylines(
                    cr,
                    sketchy_diamond_paths(min_x, min_y, w, h, shape.seed),
                    stroke_rgba=stroke_rgba,
                    opacity=opacity,
                    stroke_width=shape.style.stroke_width,
                )
            elif shape.type == ShapeType.CYLINDER:
                _stroke_polylines(
                    cr,
                    sketchy_cylinder_paths(min_x, min_y, w, h, shape.seed),
                    stroke_rgba=stroke_rgba,
                    opacity=opacity,
                    stroke_width=shape.style.stroke_width,
                )
            else:
                cr.stroke()
        else:
            cr.stroke()
            # Draw inner front arc of the top cap for clean database cylinders
            if shape.type == ShapeType.CYLINDER and w > 0.0 and h > 0.0:
                cap_ry = max(2.0, min(h * 0.18, w * 0.16))
                cx = min_x + w / 2.0
                rx = w / 2.0
                cr.save()
                cr.new_path()
                cr.translate(cx, min_y + cap_ry)
                cr.scale(rx, cap_ry)
                cr.arc(0.0, 0.0, 1.0, 0.0, math.pi)
                cr.restore()
                cr.stroke()

    if shape.text and not skip_text:
        cr.set_dash([])
        text_y = min_y
        text_h = h
        if shape.type == ShapeType.CYLINDER:
            cap_ry = max(2.0, min(h * 0.18, w * 0.16))
            top_extra = min(h * 0.36, cap_ry * 1.8)
            text_y = min_y + top_extra
            text_h = max(12.0, h - top_extra)
        _draw_wrapped_shape_text(cr, shape, min_x, text_y, w, text_h, stroke_rgba, opacity)

    cr.restore()


def _draw_table(
    cr: cairo.Context,
    shape: Shape,
    min_x: float,
    min_y: float,
    w: float,
    h: float,
    stroke_rgba: tuple[float, float, float, float] | None,
    fill_rgba: tuple[float, float, float, float] | None,
    *,
    dark: bool,
    opacity: float,
    corner_radius: float,
    skip_title: bool = False,
) -> None:
    rad = min(corner_radius, w * 0.12, h * 0.12)
    header_h = min(TABLE_HEADER_H, h)
    base_bg = (0.145, 0.149, 0.161, 1.0) if dark else (1.0, 1.0, 1.0, 1.0)
    border_rgba = stroke_rgba if stroke_rgba is not None else ((0.85, 0.85, 0.88, 1.0) if dark else (0.18, 0.18, 0.2, 1.0))
    header_tint = fill_rgba if fill_rgba is not None else border_rgba
    header_alpha = (0.28 if fill_rgba is not None else 0.14) * opacity
    divider_alpha = 0.22 * opacity
    text_primary = (0.94, 0.94, 0.96, 1.0) if dark else (0.12, 0.12, 0.14, 1.0)
    text_muted = (0.68, 0.70, 0.74, 1.0) if dark else (0.38, 0.40, 0.44, 1.0)

    # Solid card body so canvas grid lines never obscure schema rows
    cr.save()
    _rounded_rect_path(cr, min_x, min_y, w, h, rad)
    cr.set_source_rgba(base_bg[0], base_bg[1], base_bg[2], base_bg[3] * opacity)
    cr.fill()
    cr.restore()

    # Clipped tinted header band
    cr.save()
    _rounded_rect_path(cr, min_x, min_y, w, h, rad)
    cr.clip()
    cr.rectangle(min_x, min_y, w, header_h)
    cr.set_source_rgba(header_tint[0], header_tint[1], header_tint[2], header_alpha)
    cr.fill()

    # Header divider + subtle horizontal row dividers
    cr.set_dash([])
    if not shape.style.rough:
        cr.set_source_rgba(border_rgba[0], border_rgba[1], border_rgba[2], 0.55 * opacity)
        cr.set_line_width(max(1.0, shape.style.stroke_width * 0.65))
        cr.move_to(min_x, min_y + header_h)
        cr.line_to(min_x + w, min_y + header_h)
        cr.stroke()
    else:
        _stroke_polylines(
            cr,
            sketchy_line_paths(min_x, min_y + header_h, min_x + w, min_y + header_h, shape.seed + 7),
            stroke_rgba=border_rgba,
            opacity=opacity * 0.7,
            stroke_width=max(1.0, shape.style.stroke_width * 0.65),
        )

    cols = shape.table_columns
    cr.set_source_rgba(border_rgba[0], border_rgba[1], border_rgba[2], divider_alpha)
    cr.set_line_width(1.0)
    for idx in range(1, len(cols)):
        ry = min_y + header_h + idx * TABLE_ROW_H
        if ry >= min_y + h - 2.0:
            break
        cr.move_to(min_x + 8.0, ry)
        cr.line_to(min_x + w - 8.0, ry)
    cr.stroke()

    # Header title
    if not skip_title:
        title = shape.table_title or shape.text or TABLE_DEFAULT_TITLE
        if _HAS_PANGO:
            layout = PangoCairo.create_layout(cr)
            desc = Pango.FontDescription()
            desc.set_family(FONT_FAMILY_TO_PANGO.get(normalize_font_family(shape.font_family), 'Sans'))
            desc.set_weight(Pango.Weight.BOLD)
            desc.set_size(max(1, int(round(13.0 * Pango.SCALE))))
            layout.set_font_description(desc)
            layout.set_width(int(max(20.0, w - 24.0) * Pango.SCALE))
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            layout.set_text(title, -1)
            _ink, logical = layout.get_pixel_extents()
            cr.set_source_rgba(text_primary[0], text_primary[1], text_primary[2], opacity)
            cr.move_to(min_x + 12.0, min_y + (header_h - logical.height) / 2.0)
            PangoCairo.show_layout(cr, layout)
        else:
            cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(13.0)
            cr.set_source_rgba(text_primary[0], text_primary[1], text_primary[2], opacity)
            cr.move_to(min_x + 12.0, min_y + header_h * 0.64)
            cr.show_text(title)

    # Column rows: optional key badge + column name + right-aligned mono type
    badge_colors = {
        'PK': (0.898, 0.647, 0.039),
        'FK': (0.208, 0.518, 0.894),
        'UQ': (0.180, 0.761, 0.494),
    }
    for idx, col in enumerate(cols):
        ry = min_y + header_h + idx * TABLE_ROW_H
        if ry + 8.0 > min_y + h:
            break
        key = str(col.get('key', '')).strip().upper()
        name = str(col.get('name', ''))
        ctype = str(col.get('type', ''))
        cursor_x = min_x + 12.0

        if key:
            br, bg_c, bb = badge_colors.get(key, (0.55, 0.55, 0.6))
            bw = max(24.0, len(key) * 7.2 + 8.0)
            bh = 16.0
            by = ry + (TABLE_ROW_H - bh) / 2.0
            cr.new_path()
            _rounded_rect_path(cr, cursor_x, by, bw, bh, 4.0)
            cr.set_source_rgba(br, bg_c, bb, 0.22 * opacity)
            cr.fill_preserve()
            cr.set_source_rgba(br, bg_c, bb, 0.85 * opacity)
            cr.set_line_width(0.8)
            cr.stroke()
            if _HAS_PANGO:
                bl = PangoCairo.create_layout(cr)
                bdesc = Pango.FontDescription.from_string('Monospace Bold 8')
                bl.set_font_description(bdesc)
                bl.set_text(key, -1)
                _bi, blog = bl.get_pixel_extents()
                cr.set_source_rgba(br, bg_c, bb, opacity)
                cr.move_to(cursor_x + (bw - blog.width) / 2.0, by + (bh - blog.height) / 2.0)
                PangoCairo.show_layout(cr, bl)
            cursor_x += bw + 7.0

        type_w = 0.0
        if ctype and _HAS_PANGO:
            tl = PangoCairo.create_layout(cr)
            tdesc = Pango.FontDescription.from_string('Monospace 9.5')
            tl.set_font_description(tdesc)
            tl.set_text(ctype, -1)
            _ti, tlog = tl.get_pixel_extents()
            type_w = float(tlog.width)
            cr.set_source_rgba(text_muted[0], text_muted[1], text_muted[2], opacity)
            cr.move_to(min_x + w - 12.0 - type_w, ry + (TABLE_ROW_H - tlog.height) / 2.0)
            PangoCairo.show_layout(cr, tl)

        if name and _HAS_PANGO:
            avail_w = max(20.0, (min_x + w - 12.0 - type_w - (8.0 if type_w > 0 else 0.0)) - cursor_x)
            nl = PangoCairo.create_layout(cr)
            ndesc = Pango.FontDescription()
            ndesc.set_family(FONT_FAMILY_TO_PANGO.get(normalize_font_family(shape.font_family), 'Sans'))
            ndesc.set_size(max(1, int(round(10.5 * Pango.SCALE))))
            nl.set_font_description(ndesc)
            nl.set_width(int(avail_w * Pango.SCALE))
            nl.set_ellipsize(Pango.EllipsizeMode.END)
            nl.set_text(name, -1)
            _ni, nlog = nl.get_pixel_extents()
            cr.set_source_rgba(text_primary[0], text_primary[1], text_primary[2], opacity)
            cr.move_to(cursor_x, ry + (TABLE_ROW_H - nlog.height) / 2.0)
            PangoCairo.show_layout(cr, nl)

    cr.restore()

    # Outer border
    if stroke_rgba is not None and shape.style.stroke_width > 0:
        cr.set_line_width(shape.style.stroke_width)
        _apply_stroke_style(cr, shape.style.stroke_style, shape.style.stroke_width)
        if shape.style.rough:
            _stroke_polylines(
                cr,
                sketchy_rect_paths(min_x, min_y, w, h, shape.seed),
                stroke_rgba=border_rgba,
                opacity=opacity,
                stroke_width=shape.style.stroke_width,
            )
        else:
            cr.new_path()
            _rounded_rect_path(cr, min_x, min_y, w, h, rad)
            cr.set_source_rgba(border_rgba[0], border_rgba[1], border_rgba[2], border_rgba[3] * opacity)
            cr.stroke()


def _build_box_path(
    cr: cairo.Context,
    shape_type: ShapeType,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    corner_radius: float = 8.0,
) -> None:
    if shape_type in (ShapeType.RECTANGLE, ShapeType.TABLE):
        _rounded_rect_path(cr, x, y, w, h, min(corner_radius, w * 0.2, h * 0.2))
    elif shape_type == ShapeType.ELLIPSE:
        cx = x + w / 2.0
        cy = y + h / 2.0
        rx = w / 2.0
        ry = h / 2.0
        if rx <= 0.0 or ry <= 0.0:
            return
        cr.save()
        cr.translate(cx, cy)
        cr.scale(rx, ry)
        cr.arc(0.0, 0.0, 1.0, 0.0, 2.0 * math.pi)
        cr.restore()
    elif shape_type == ShapeType.DIAMOND:
        cx = x + w / 2.0
        cy = y + h / 2.0
        _rounded_polygon_path(
            cr,
            [(cx, y), (x + w, cy), (cx, y + h), (x, cy)],
            min(corner_radius * 1.25, w * 0.12, h * 0.12),
        )
    elif shape_type == ShapeType.CYLINDER:
        if w <= 0.0 or h <= 0.0:
            return
        cx = x + w / 2.0
        rx = w / 2.0
        cap_ry = max(2.0, min(h * 0.18, w * 0.16))
        top_cy = y + cap_ry
        bot_cy = y + h - cap_ry
        cr.new_path()
        # Top cap upper half (right -> left over the top)
        cr.save()
        cr.translate(cx, top_cy)
        cr.scale(rx, cap_ry)
        cr.arc(0.0, 0.0, 1.0, math.pi, 2.0 * math.pi)
        cr.restore()
        # Right vertical side down to bottom cap
        cr.line_to(x + w, bot_cy)
        # Bottom cap lower half (right -> left under the bottom)
        cr.save()
        cr.translate(cx, bot_cy)
        cr.scale(rx, cap_ry)
        cr.arc(0.0, 0.0, 1.0, 0.0, math.pi)
        cr.restore()
        cr.close_path()


def draw_binding_preview(
    cr: cairo.Context,
    camera: Camera,
    shape: Shape,
    *,
    accent_rgba: tuple[float, float, float, float] | None = None,
) -> None:
    """Highlight a shape border while an arrow endpoint hovers to bind to it."""
    if accent_rgba is not None:
        r, g, b, _ = accent_rgba
        fill_color = (r, g, b, 0.12)
        border_color = (r, g, b, 0.85)
    else:
        fill_color = _SELECTION_FILL
        border_color = _BIND_PREVIEW_COLOR
    inv_zoom = 1.0 / max(camera.zoom, 1e-6)
    x1, y1, x2, y2 = shape.normalized_bounds()
    pad = 6.0 * inv_zoom

    cr.save()
    if shape.rotation != 0.0:
        cx, cy = shape_center(shape)
        cr.translate(cx, cy)
        cr.rotate(shape.rotation)
        cr.translate(-cx, -cy)
    _build_box_path(cr, shape.type, x1 - pad, y1 - pad, (x2 - x1) + pad * 2.0, (y2 - y1) + pad * 2.0)
    cr.set_source_rgba(*fill_color)
    cr.fill_preserve()
    cr.set_source_rgba(*border_color)
    cr.set_line_width(2.5 * inv_zoom)
    cr.stroke()
    cr.restore()


def draw_selection_overlay(
    cr: cairo.Context,
    camera: Camera,
    selected_shapes: list[Shape],
    *,
    marquee_rect: tuple[float, float, float, float] | None = None,
    dark: bool = False,
    accent_rgba: tuple[float, float, float, float] | None = None,
    editing_shape_id: str | None = None,
    editing_table_row: tuple[str, int] | None = None,
) -> None:
    """Draw selection outlines, resize/rotation/bend handles, and marquee box."""
    if accent_rgba is not None:
        r, g, b, _ = accent_rgba
        sel_color = (r, g, b, 1.0)
        sel_fill = (r, g, b, 0.12)
    else:
        sel_color = _SELECTION_COLOR
        sel_fill = _SELECTION_FILL
    inv_zoom = 1.0 / max(camera.zoom, 1e-6)
    line_w = 1.5 * inv_zoom
    half = (_HANDLE_SIZE_PX / 2.0) * inv_zoom
    handle_fill = (0.15, 0.15, 0.16, 1.0) if dark else (1.0, 1.0, 1.0, 1.0)

    if len(selected_shapes) == 1:
        shape = selected_shapes[0]
        # tldraw-style minimal endpoint + bend handles for arrows and lines
        if shape.type in (ShapeType.ARROW, ShapeType.LINE):
            if shape.locked:
                return
            sx_pt, sy_pt = shape.x, shape.y
            ex_pt, ey_pt = shape.x + shape.width, shape.y + shape.height
            ep_r = half * 1.15
            for px, py, bound in (
                (sx_pt, sy_pt, bool(shape.start_binding)),
                (ex_pt, ey_pt, bool(shape.end_binding)),
            ):
                cr.arc(px, py, ep_r, 0.0, 2.0 * math.pi)
                cr.set_source_rgba(*(sel_color if bound else handle_fill))
                cr.fill_preserve()
                cr.set_source_rgba(*(handle_fill if bound else sel_color))
                cr.set_line_width(line_w * 1.2)
                cr.stroke()
            if shape.type == ShapeType.ARROW and shape.id != editing_shape_id and not shape.text:
                bx, by = bend_handle_position(shape)
                cr.arc(bx, by, half * 1.2, 0.0, 2.0 * math.pi)
                cr.set_source_rgba(*handle_fill)
                cr.fill_preserve()
                cr.set_source_rgba(*sel_color)
                cr.set_line_width(line_w * 1.2)
                cr.stroke()
            return

        bounds = shape.normalized_bounds()
        x1, y1, x2, y2 = bounds
        mx = (x1 + x2) / 2.0
        my = (y1 + y2) / 2.0

        cr.save()
        if shape.rotation != 0.0:
            cr.translate(mx, my)
            cr.rotate(shape.rotation)
            cr.translate(-mx, -my)

        cr.set_source_rgba(*(_LOCKED_COLOR if shape.locked else sel_color))
        cr.set_line_width(line_w)
        if shape.locked:
            cr.set_dash([4.0 * inv_zoom, 3.0 * inv_zoom])
        cr.rectangle(x1, y1, x2 - x1, y2 - y1)
        cr.stroke()
        cr.restore()

        if shape.locked:
            return

        handles = selection_handles(bounds, camera.zoom, rotation=shape.rotation)
        n_pos = handles['n']
        rot_pos = handles[ROTATE_HANDLE]

        cr.set_source_rgba(*sel_color)
        cr.set_line_width(line_w)
        cr.move_to(*n_pos)
        cr.line_to(*rot_pos)
        cr.stroke()

        for name in HANDLE_NAMES:
            hx, hy = handles[name]
            cr.rectangle(hx - half, hy - half, half * 2.0, half * 2.0)
            cr.set_source_rgba(*handle_fill)
            cr.fill_preserve()
            cr.set_source_rgba(*sel_color)
            cr.set_line_width(line_w)
            cr.stroke()

        rx, ry = rot_pos
        cr.arc(rx, ry, half * 1.1, 0.0, 2.0 * math.pi)
        cr.set_source_rgba(*handle_fill)
        cr.fill_preserve()
        cr.set_source_rgba(*sel_color)
        cr.set_line_width(line_w)
        cr.stroke()

        if shape.type == ShapeType.ARROW and shape.id != editing_shape_id and not shape.text:
            bx, by = bend_handle_position(shape)
            cr.arc(bx, by, half * 1.25, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(*handle_fill)
            cr.fill_preserve()
            cr.set_source_rgba(*sel_color)
            cr.set_line_width(line_w * 1.2)
            cr.stroke()

        if shape.type == ShapeType.TABLE:
            if (
                editing_table_row is not None
                and editing_table_row[0] == shape.id
                and 0 <= editing_table_row[1] < len(shape.table_columns)
            ):
                ry = y1 + TABLE_HEADER_H + editing_table_row[1] * TABLE_ROW_H
                cr.save()
                cr.rectangle(x1 + 1.0 * inv_zoom, ry, (x2 - x1) - 2.0 * inv_zoom, TABLE_ROW_H)
                cr.set_source_rgba(sel_color[0], sel_color[1], sel_color[2], 0.16)
                cr.fill()
                cr.set_source_rgba(sel_color[0], sel_color[1], sel_color[2], 0.90)
                cr.rectangle(x1 + 1.0 * inv_zoom, ry, 3.0 * inv_zoom, TABLE_ROW_H)
                cr.fill()
                cr.restore()
            add_rect = table_add_field_rect(shape, camera.zoom)
            if add_rect is not None:
                ax1, ay1, ax2, ay2 = add_rect
                aw = ax2 - ax1
                ah = ay2 - ay1
                cr.save()
                _rounded_rect_path(cr, ax1, ay1, aw, ah, ah / 2.0)
                if dark:
                    cr.set_source_rgba(0.16, 0.165, 0.18, 0.96)
                else:
                    cr.set_source_rgba(1.0, 1.0, 1.0, 0.96)
                cr.fill_preserve()
                cr.set_source_rgba(sel_color[0], sel_color[1], sel_color[2], 0.85)
                cr.set_line_width(1.25 * inv_zoom)
                cr.stroke()
                if _HAS_PANGO:
                    lbl = PangoCairo.create_layout(cr)
                    desc = Pango.FontDescription.from_string('Sans Semi-Bold 9')
                    lbl.set_font_description(desc)
                    lbl.set_text('+ Add field', -1)
                    _li, llog = lbl.get_pixel_extents()
                    cr.translate((ax1 + ax2) / 2.0, (ay1 + ay2) / 2.0)
                    cr.scale(inv_zoom, inv_zoom)
                    cr.set_source_rgba(sel_color[0], sel_color[1], sel_color[2], 1.0)
                    cr.move_to(-llog.width / 2.0, -llog.height / 2.0)
                    PangoCairo.show_layout(cr, lbl)
                else:
                    cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                    cr.set_font_size(11.0 * inv_zoom)
                    cr.set_source_rgba(sel_color[0], sel_color[1], sel_color[2], 1.0)
                    cr.move_to(ax1 + 14.0 * inv_zoom, ay1 + ah * 0.68)
                    cr.show_text('+ Add field')
                cr.restore()

    elif len(selected_shapes) > 1:
        bounds = combined_bounds(selected_shapes)
        if bounds is not None:
            x1, y1, x2, y2 = bounds
            cr.save()
            cr.set_source_rgba(*sel_color)
            cr.set_line_width(line_w)
            cr.set_dash([5.0 * inv_zoom, 4.0 * inv_zoom])
            cr.rectangle(x1, y1, x2 - x1, y2 - y1)
            cr.stroke()
            cr.restore()

    if marquee_rect is not None:
        x1, y1, x2, y2 = marquee_rect
        cr.save()
        cr.rectangle(x1, y1, x2 - x1, y2 - y1)
        cr.set_source_rgba(*sel_fill)
        cr.fill_preserve()
        cr.set_source_rgba(*sel_color)
        cr.set_line_width(1.0 * inv_zoom)
        cr.set_dash([4.0 * inv_zoom, 3.0 * inv_zoom])
        cr.stroke()
        cr.restore()


_MAX_RASTER_DIM = 1024
_MAX_RASTER_AREA = 512 * 512


def _quantize_raster_scale(effective_zoom: float) -> float:
    """Return a ceiling half-stop power-of-two scale in [1.0, 4.0] (or 0.5 far out).

    Flooring at 1.0 for normal working zooms (>= 0.50) avoids caching blurry
    sub-1x textures (e.g. 0.707x at 68%) that look smeared when zoomed to 100%.
    """
    z = max(effective_zoom, 0.05)
    if 0.50 <= z <= 1.01:
        return 1.0
    return min(4.0, max(0.5, 2.0 ** (math.ceil(math.log2(z) * 2.0) / 2.0)))


class ShapeRenderCache:
    """Byte-budgeted LRU cache storing GPU Gdk.MemoryTextures or Cairo fallback surfaces.

    Once a shape is uploaded to a ``Gdk.MemoryTexture``, its backing
    ``cairo.ImageSurface`` is released immediately to halve memory usage.
    """

    def __init__(
        self,
        max_entries: int = 4096,
        max_bytes: int = 64 * 1024 * 1024,
    ):
        self._max_entries = max_entries
        self._max_bytes = max_bytes
        # id -> (key, surface, origin_x, origin_y, raster_scale)
        # raster_scale == 0.0 denotes a vector RecordingSurface in world coordinates.
        self._entries: dict[str, tuple[tuple, cairo.Surface, float, float, float]] = {}
        # id -> (key, Gdk.MemoryTexture, ox, oy, world_w, world_h, stored_scale, byte_size)
        self._textures: dict[str, tuple[tuple, object, float, float, float, float, float, int]] = {}
        # Shared LRU tracking: id -> estimated byte footprint
        self._lru: OrderedDict[str, int] = OrderedDict()
        self._total_bytes = 0
        self._frame_budget = 20
        self._frame_rebuilds = 0
        self._deferred_rebuilds = False

    @property
    def total_bytes(self) -> int:
        return self._total_bytes

    @property
    def needs_more_frames(self) -> bool:
        return self._deferred_rebuilds

    def begin_frame(self, rebuild_budget: int = 20) -> None:
        """Reset per-frame zoom rebuild accounting before rendering a frame."""
        self._frame_budget = max(1, int(rebuild_budget))
        self._frame_rebuilds = 0
        self._deferred_rebuilds = False

    def _touch(self, shape_id: str, byte_size: int | None = None) -> None:
        if byte_size is not None:
            prev = self._lru.get(shape_id, 0)
            self._total_bytes += byte_size - prev
            self._lru[shape_id] = byte_size
        if shape_id in self._lru:
            self._lru.move_to_end(shape_id)

    def _evict_if_needed(self) -> None:
        while len(self._lru) > self._max_entries or (
            self._total_bytes > self._max_bytes and len(self._lru) > 1
        ):
            evicted_id, evicted_bytes = self._lru.popitem(last=False)
            self._total_bytes = max(0, self._total_bytes - evicted_bytes)
            self._entries.pop(evicted_id, None)
            self._textures.pop(evicted_id, None)

    def _compute_padding(self, shape: Shape, x1: float, y1: float, x2: float, y2: float) -> float:
        sw_pad = shape.style.stroke_width * 0.75 + 2.0
        pad = max(16.0, shape.style.stroke_width * 4.0) if shape.is_highlighter else sw_pad
        if shape.text:
            if shape.type in (ShapeType.TEXT, ShapeType.ARROW, ShapeType.LINE):
                pad = max(pad, shape.font_size * 0.65 + sw_pad)
            else:
                # Boxed labels stay inside bounds; small margin protects ascenders/descenders
                pad = max(pad, min(12.0, shape.font_size * 0.45) + sw_pad)
        if shape.type == ShapeType.FRAME:
            pad = max(pad, 36.0)
        if shape.rotation:
            diag = math.hypot(x2 - x1, y2 - y1) * 0.25
            pad = max(pad, diag + sw_pad)
        return pad

    @staticmethod
    def _key(shape: Shape, dark: bool) -> tuple:
        style = shape.style
        pts_key = tuple(shape.points) if shape.points else ()
        press_key = tuple(round(p, 2) for p in shape.pressures) if shape.pressures else ()
        return (
            dark,
            shape.type.value,
            shape.x,
            shape.y,
            shape.width,
            shape.height,
            shape.rotation,
            shape.curve_offset,
            style.stroke,
            style.fill,
            style.stroke_width,
            style.opacity,
            style.stroke_style.value,
            style.rough,
            shape.seed,
            pts_key,
            press_key,
            shape.is_highlighter,
            shape.text,
            shape.font_size,
            shape.font_family,
            shape.text_align,
            shape.start_arrow,
            shape.end_arrow,
            shape.asset_id,
            shape.table_title,
            tuple((c.get('name', ''), c.get('type', ''), c.get('key', '')) for c in shape.table_columns),
        )

    def _build_entry(
        self,
        shape: Shape,
        visual_key: tuple,
        raster_scale: float,
        *,
        dark: bool,
        assets: dict[str, bytes] | None,
        corner_radius: float,
    ) -> tuple[tuple, cairo.Surface, float, float, float]:
        x1, y1, x2, y2 = shape.bounding_box()
        pad = self._compute_padding(shape, x1, y1, x2, y2)
        ox = x1 - pad
        oy = y1 - pad
        ox2 = x2 + pad
        oy2 = y2 + pad
        if shape.type in (ShapeType.ARROW, ShapeType.LINE) and shape.text:
            pill = _arrow_label_pill_rect(shape, shape.text)
            if pill is not None:
                _mx, _my, _tw, _th, lbx, lby, lbw, lbh = pill
                label_pad = 6.0
                ox = min(ox, lbx - label_pad)
                oy = min(oy, lby - label_pad)
                ox2 = max(ox2, lbx + lbw + label_pad)
                oy2 = max(oy2, lby + lbh + label_pad)
        world_w = max(1.0, ox2 - ox)
        world_h = max(1.0, oy2 - oy)
        pw = int(math.ceil(world_w * raster_scale))
        ph = int(math.ceil(world_h * raster_scale))

        use_raster = (
            shape.type not in (ShapeType.FRAME, ShapeType.TABLE)
            and 1 <= pw <= _MAX_RASTER_DIM
            and 1 <= ph <= _MAX_RASTER_DIM
            and pw * ph <= _MAX_RASTER_AREA
        )
        if use_raster:
            # Snap texture origin to integer texels to avoid half-pixel bilinear blur
            ox = math.floor(ox * raster_scale) / raster_scale
            oy = math.floor(oy * raster_scale) / raster_scale
            world_w = max(1.0, ox2 - ox)
            world_h = max(1.0, oy2 - oy)
            pw = int(math.ceil(world_w * raster_scale))
            ph = int(math.ceil(world_h * raster_scale))
            surface: cairo.Surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, pw, ph)
            rec_cr = cairo.Context(surface)
            rec_cr.scale(raster_scale, raster_scale)
            rec_cr.translate(-ox, -oy)
            draw_shape(rec_cr, shape, dark=dark, assets=assets, corner_radius=corner_radius)
            surface.flush()
            stored_scale = raster_scale
            byte_size = surface.get_stride() * ph
        else:
            extents = cairo.Rectangle(ox, oy, world_w, world_h)
            surface = cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, extents)
            rec_cr = cairo.Context(surface)
            draw_shape(rec_cr, shape, dark=dark, assets=assets, corner_radius=corner_radius)
            stored_scale = 0.0
            byte_size = 1024

        entry = (visual_key, surface, ox, oy, stored_scale)
        self._entries[shape.id] = entry
        self._textures.pop(shape.id, None)
        self._touch(shape.id, byte_size)
        self._evict_if_needed()
        return entry

    def get_entry(
        self,
        shape: Shape,
        *,
        dark: bool = False,
        assets: dict[str, bytes] | None = None,
        corner_radius: float = 8.0,
        zoom: float = 1.0,
        device_scale: float = 1.0,
    ) -> tuple[tuple, cairo.Surface, float, float, float]:
        """Return (or build) the cached Cairo surface entry for ``shape``."""
        effective_zoom = max(zoom * device_scale, 0.05)
        visual_key = (*self._key(shape, dark), corner_radius)
        entry = self._entries.get(shape.id)
        needs_rebuild = entry is None or entry[0] != visual_key
        if not needs_rebuild:
            stored_scale = entry[4]
            if stored_scale > 0.0 and (
                effective_zoom > stored_scale * 1.45 or effective_zoom < stored_scale * 0.40
            ):
                needs_rebuild = True
        if needs_rebuild:
            return self._build_entry(
                shape,
                visual_key,
                _quantize_raster_scale(effective_zoom),
                dark=dark,
                assets=assets,
                corner_radius=corner_radius,
            )
        self._touch(shape.id)
        return entry

    def get_texture_entry(
        self,
        shape: Shape,
        *,
        dark: bool = False,
        assets: dict[str, bytes] | None = None,
        corner_radius: float = 8.0,
        zoom: float = 1.0,
        device_scale: float = 1.0,
    ) -> tuple[object | None, float, float, float, float]:
        """Return ``(Gdk.MemoryTexture | None, ox, oy, world_w, world_h)`` for GPU upload.

        Drops the intermediate Cairo ``ImageSurface`` once uploaded to keep RAM low.
        """
        effective_zoom = max(zoom * device_scale, 0.05)
        visual_key = (*self._key(shape, dark), corner_radius)
        tex_entry = self._textures.get(shape.id)
        if tex_entry is not None and tex_entry[0] == visual_key:
            _k, tex, ox, oy, world_w, world_h, stored_scale, _b = tex_entry
            out_of_band = effective_zoom > stored_scale * 1.20 or effective_zoom < stored_scale * 0.40
            if not out_of_band:
                self._touch(shape.id)
                return (tex, ox, oy, world_w, world_h)
            if self._frame_rebuilds >= self._frame_budget:
                # Reuse existing texture smoothly during zoom bursts; sharpen on next frames
                self._deferred_rebuilds = True
                self._touch(shape.id)
                return (tex, ox, oy, world_w, world_h)
            self._frame_rebuilds += 1

        entry = self.get_entry(
            shape,
            dark=dark,
            assets=assets,
            corner_radius=corner_radius,
            zoom=zoom,
            device_scale=device_scale,
        )
        _k, surface, ox, oy, stored_scale = entry
        if stored_scale <= 0.0 or not isinstance(surface, cairo.ImageSurface):
            return (None, ox, oy, 0.0, 0.0)
        w_px = surface.get_width()
        h_px = surface.get_height()
        inv_scale = 1.0 / stored_scale
        world_w = w_px * inv_scale
        world_h = h_px * inv_scale
        try:
            import sys

            import gi

            gi.require_version('Gdk', '4.0')
            from gi.repository import Gdk, GLib

            fmt = (
                Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED
                if sys.byteorder == 'little'
                else Gdk.MemoryFormat.A8R8G8B8_PREMULTIPLIED
            )
            surface.flush()
            data = bytes(surface.get_data())
            byte_size = len(data)
            texture = Gdk.MemoryTexture.new(w_px, h_px, fmt, GLib.Bytes.new(data), surface.get_stride())
            self._textures[shape.id] = (visual_key, texture, ox, oy, world_w, world_h, stored_scale, byte_size)
            # Release duplicate Cairo ImageSurface immediately (~50% RAM savings)
            self._entries.pop(shape.id, None)
            self._touch(shape.id, byte_size)
            self._evict_if_needed()
            return (texture, ox, oy, world_w, world_h)
        except Exception:
            return (None, ox, oy, world_w, world_h)

    def draw_cached(
        self,
        cr: cairo.Context,
        shape: Shape,
        *,
        dark: bool = False,
        assets: dict[str, bytes] | None = None,
        corner_radius: float = 8.0,
        zoom: float = 1.0,
        device_scale: float = 1.0,
    ) -> None:
        _k, surface, ox, oy, stored_scale = self.get_entry(
            shape,
            dark=dark,
            assets=assets,
            corner_radius=corner_radius,
            zoom=zoom,
            device_scale=device_scale,
        )
        if stored_scale > 0.0:
            cr.save()
            cr.translate(ox, oy)
            inv_scale = 1.0 / stored_scale
            cr.scale(inv_scale, inv_scale)
            cr.set_source_surface(surface, 0.0, 0.0)
            cr.paint()
            cr.restore()
        else:
            cr.set_source_surface(surface, 0.0, 0.0)
            cr.paint()

    def prune(self, live_ids: set[str]) -> None:
        stale = [sid for sid in self._lru if sid not in live_ids]
        for sid in stale:
            self._total_bytes = max(0, self._total_bytes - self._lru.pop(sid, 0))
            self._entries.pop(sid, None)
            self._textures.pop(sid, None)

    def clear(self) -> None:
        self._entries.clear()
        self._textures.clear()
        self._lru.clear()
        self._total_bytes = 0
        self._deferred_rebuilds = False


def draw_eraser_trail(
    cr: cairo.Context,
    camera: Camera,
    trail: list[tuple[float, float]],
) -> None:
    """Draw a subtle fading ribbon showing the active stroke-eraser path."""
    if len(trail) < 2:
        return
    inv_zoom = 1.0 / max(camera.zoom, 1e-6)
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    n = len(trail) - 1
    for i in range(n):
        frac = (i + 1) / n
        cr.set_source_rgba(0.88, 0.25, 0.25, 0.45 * frac)
        cr.set_line_width((4.0 + 6.0 * frac) * inv_zoom)
        cr.move_to(*trail[i])
        cr.line_to(*trail[i + 1])
        cr.stroke()
    cr.restore()


def draw_snap_guides(
    cr: cairo.Context,
    camera: Camera,
    guides: list,
) -> None:
    """Draw temporary alignment snap guide lines during drag."""
    if not guides:
        return
    inv_zoom = 1.0 / max(camera.zoom, 1e-6)
    cr.save()
    cr.set_source_rgba(*_SNAP_GUIDE_COLOR)
    cr.set_line_width(1.0 * inv_zoom)
    cr.set_dash([4.0 * inv_zoom, 3.0 * inv_zoom])
    for guide in guides:
        if guide.orientation == 'v':
            cr.move_to(guide.position, guide.start)
            cr.line_to(guide.position, guide.end)
        else:
            cr.move_to(guide.start, guide.position)
            cr.line_to(guide.end, guide.position)
    cr.stroke()
    cr.restore()


def render_scene(
    cr: cairo.Context,
    camera: Camera,
    shapes: list[Shape],
    width: float,
    height: float,
    *,
    dark: bool = False,
    draft_shape: Shape | None = None,
    selected_ids: set[str] | None = None,
    marquee_rect: tuple[float, float, float, float] | None = None,
    render_cache: ShapeRenderCache | None = None,
    binding_preview_id: str | None = None,
    eraser_trail: list[tuple[float, float]] | None = None,
    snap_guides: list | None = None,
    assets: dict[str, bytes] | None = None,
    editing_shape_id: str | None = None,
    live_edit_text: str | None = None,
    accent_rgba: tuple[float, float, float, float] | None = None,
    background_style: str = 'grid',
    show_origin_axes: bool = True,
    corner_radius: float = 8.0,
    page_mode: bool = False,
    page_preset: str = 'slide_16_9',
    device_scale: float = 1.0,
) -> None:
    """Render the full canvas scene: grid, shapes, previews, selection, draft."""
    draw_grid(
        cr,
        camera,
        width,
        height,
        dark=dark,
        background_style=background_style,
        show_origin_axes=show_origin_axes,
        page_mode=page_mode,
        page_preset=page_preset,
    )

    visible = camera.visible_world_rect(width, height)

    cr.save()
    cr.scale(camera.zoom, camera.zoom)
    cr.translate(-camera.x, -camera.y)

    def _draw_one(shape: Shape) -> None:
        if editing_shape_id and shape.id == editing_shape_id:
            draw_shape(
                cr,
                shape,
                dark=dark,
                assets=assets,
                skip_text=True,
                label_cutout_text=live_edit_text if live_edit_text is not None else '',
                corner_radius=corner_radius,
            )
        elif render_cache is not None:
            render_cache.draw_cached(
                cr,
                shape,
                dark=dark,
                assets=assets,
                corner_radius=corner_radius,
                zoom=camera.zoom,
                device_scale=device_scale,
            )
        else:
            draw_shape(cr, shape, dark=dark, assets=assets, corner_radius=corner_radius)

    # Single-pass culling, layer bucketing, binding preview lookup, and selection collection
    frames: list[Shape] = []
    highlighters: list[Shape] = []
    normal: list[Shape] = []
    binding_preview_shape: Shape | None = None
    selected_shapes: list[Shape] = []
    sel_ids = selected_ids or None
    for shape in shapes:
        if binding_preview_id and shape.id == binding_preview_id:
            binding_preview_shape = shape
        if sel_ids and shape.id in sel_ids:
            selected_shapes.append(shape)
        if not shape.intersects_rect(visible):
            continue
        if shape.type == ShapeType.FRAME:
            frames.append(shape)
        elif shape.is_highlighter:
            highlighters.append(shape)
        else:
            normal.append(shape)

    for shape in frames:
        _draw_one(shape)
    for shape in highlighters:
        _draw_one(shape)
    for shape in normal:
        _draw_one(shape)

    if binding_preview_shape is not None:
        draw_binding_preview(cr, camera, binding_preview_shape, accent_rgba=accent_rgba)

    if draft_shape is not None:
        draw_shape(cr, draft_shape, dark=dark, alpha_multiplier=0.75, corner_radius=corner_radius)

    if snap_guides:
        draw_snap_guides(cr, camera, snap_guides)

    if eraser_trail:
        draw_eraser_trail(cr, camera, eraser_trail)

    if selected_shapes or marquee_rect is not None:
        draw_selection_overlay(
            cr,
            camera,
            selected_shapes,
            marquee_rect=marquee_rect,
            dark=dark,
            accent_rgba=accent_rgba,
            editing_shape_id=editing_shape_id,
        )

    cr.restore()
