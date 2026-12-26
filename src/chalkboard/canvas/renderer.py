# SPDX-License-Identifier: GPL-3.0-or-later
"""Cairo + Pango scene renderer for shapes, selection overlays, and grid."""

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
)
from ..core.rough import (
    sketchy_diamond_paths,
    sketchy_ellipse_paths,
    sketchy_line_paths,
    sketchy_rect_paths,
)
from ..core.shape import Shape, ShapeType
from ..core.style import StrokeStyle, parse_hex_color
from .grid import draw_grid

_DEFAULT_DARK_STROKE = (0.94, 0.94, 0.95, 1.0)
_DEFAULT_LIGHT_HEX = {'#222222', '#222', '#1e1e1e', '#000000', '#000'}
_SELECTION_COLOR = (0.208, 0.518, 0.894, 1.0)  # Adwaita blue #3584e4
_SELECTION_FILL = (0.208, 0.518, 0.894, 0.12)
_BIND_PREVIEW_COLOR = (0.208, 0.518, 0.894, 0.85)
_BEND_HANDLE_COLOR = (0.569, 0.255, 0.675, 1.0)  # Adwaita purple #9141ac
_SNAP_GUIDE_COLOR = (0.902, 0.224, 0.424, 0.90)  # Crisp rose/coral guide
_LOCKED_COLOR = (0.60, 0.60, 0.62, 0.90)
_HANDLE_SIZE_PX = 8.0


def _resolve_stroke_rgba(color: str | None, dark: bool) -> tuple[float, float, float, float] | None:
    if color is not None and dark and color.strip().lower() in _DEFAULT_LIGHT_HEX:
        return _DEFAULT_DARK_STROKE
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


def _stroke_polylines(cr: cairo.Context, paths: list[list[tuple[float, float]]]) -> None:
    for pts in paths:
        if len(pts) < 2:
            continue
        cr.move_to(*pts[0])
        for px, py in pts[1:]:
            cr.line_to(px, py)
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

    if _HAS_PANGO:
        layout = PangoCairo.create_layout(cr)
        font_desc = Pango.FontDescription.from_string(f'Sans {int(round(shape.font_size))}')
        layout.set_font_description(font_desc)
        layout.set_text(shape.text, -1)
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
    pad = 10.0
    max_w = max(20.0, w - pad * 2.0)
    r, g, b, a = stroke_rgba
    cr.set_source_rgba(r, g, b, a * opacity)

    if _HAS_PANGO:
        layout = PangoCairo.create_layout(cr)
        font_desc = Pango.FontDescription.from_string(f'Sans {max(10, int(round(shape.font_size - 2)))}')
        layout.set_font_description(font_desc)
        layout.set_width(int(max_w * Pango.SCALE))
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        layout.set_alignment(Pango.Alignment.CENTER)
        layout.set_text(shape.text, -1)
        _ink, logical = layout.get_pixel_extents()
        tx = x + (w - max_w) / 2.0
        ty = y + (h - logical.height) / 2.0
        cr.move_to(tx, ty)
        PangoCairo.show_layout(cr, layout)
    else:
        cr.select_font_face('Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(max(10.0, shape.font_size - 2.0))
        ext = cr.text_extents(shape.text)
        cr.move_to(x + (w - ext.width) / 2.0, y + (h + ext.height) / 2.0)
        cr.show_text(shape.text)


def _draw_arrow_label(
    cr: cairo.Context,
    shape: Shape,
    stroke_rgba: tuple[float, float, float, float] | None,
    *,
    dark: bool,
    opacity: float,
) -> None:
    if not shape.text or stroke_rgba is None:
        return
    mx, my = arrow_midpoint(
        shape.x,
        shape.y,
        shape.x + shape.width,
        shape.y + shape.height,
        shape.curve_offset,
    )
    font_size = max(12.0, shape.font_size - 4.0)
    if _HAS_PANGO:
        layout = PangoCairo.create_layout(cr)
        font_desc = Pango.FontDescription.from_string(f'Sans {int(round(font_size))}')
        layout.set_font_description(font_desc)
        layout.set_alignment(Pango.Alignment.CENTER)
        layout.set_text(shape.text, -1)
        _ink, logical = layout.get_pixel_extents()
        tw, th = float(logical.width), float(logical.height)
        pad_x, pad_y = 6.0, 3.0
        bg = (0.118, 0.118, 0.125, 0.92) if dark else (0.980, 0.980, 0.984, 0.92)
        cr.set_source_rgba(*bg)
        cr.rectangle(mx - tw / 2.0 - pad_x, my - th / 2.0 - pad_y, tw + pad_x * 2.0, th + pad_y * 2.0)
        cr.fill()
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
        if stroke_rgba is not None and shape.style.stroke_width > 0:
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
                _stroke_polylines(cr, sketchy_line_paths(x1, y1, x2, y2, shape.seed))
                from_end = (x1, y1)
                from_start = (x2, y2)
            else:
                cr.line_to(x2, y2)
                cr.stroke()
                from_end = (x1, y1)
                from_start = (x2, y2)
            if shape.end_arrow == 'arrow':
                _draw_arrowhead(cr, x2, y2, from_end[0], from_end[1], shape.style.stroke_width)
            if shape.start_arrow == 'arrow':
                _draw_arrowhead(cr, x1, y1, from_start[0], from_start[1], shape.style.stroke_width)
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

    _build_box_path(cr, shape.type, min_x, min_y, w, h)

    if shape.type == ShapeType.FRAME:
        # Subtle tinted backdrop + rounded dashed/solid frame + title caption
        bg = (1.0, 1.0, 1.0, 0.03 * opacity) if dark else (0.0, 0.0, 0.0, 0.025 * opacity)
        border = (1.0, 1.0, 1.0, 0.28 * opacity) if dark else (0.0, 0.0, 0.0, 0.28 * opacity)
        cr.new_path()
        cr.rectangle(min_x, min_y, w, h)
        cr.set_source_rgba(*bg)
        cr.fill_preserve()
        cr.set_source_rgba(*border)
        cr.set_line_width(1.5)
        cr.set_dash([])
        cr.stroke()

        title = shape.text or 'Frame'
        label_color = (0.85, 0.85, 0.88, 0.85 * opacity) if dark else (0.25, 0.25, 0.28, 0.85 * opacity)
        cr.set_source_rgba(*label_color)
        if _HAS_PANGO:
            layout = PangoCairo.create_layout(cr)
            layout.set_font_description(Pango.FontDescription.from_string('Sans Bold 11'))
            layout.set_text(title, -1)
            cr.move_to(min_x, min_y - 20.0)
            PangoCairo.show_layout(cr, layout)
        cr.restore()
        return

    if shape.type == ShapeType.NOTE:
        # Soft drop shadow
        cr.new_path()
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.16 * opacity)
        cr.rectangle(min_x + 3.0, min_y + 4.0, w, h)
        cr.fill()
        # Sticky note body
        note_fill = fill_rgba if fill_rgba is not None else (0.988, 0.945, 0.569, 1.0)
        cr.rectangle(min_x, min_y, w, h)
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
                _stroke_polylines(cr, sketchy_rect_paths(min_x, min_y, w, h, shape.seed))
            elif shape.type == ShapeType.ELLIPSE:
                _stroke_polylines(
                    cr,
                    sketchy_ellipse_paths(min_x + w / 2.0, min_y + h / 2.0, w / 2.0, h / 2.0, shape.seed),
                )
            elif shape.type == ShapeType.DIAMOND:
                _stroke_polylines(cr, sketchy_diamond_paths(min_x, min_y, w, h, shape.seed))
            else:
                cr.stroke()
        else:
            cr.stroke()

    if shape.text and not skip_text:
        cr.set_dash([])
        _draw_wrapped_shape_text(cr, shape, min_x, min_y, w, h, stroke_rgba, opacity)

    cr.restore()


def _build_box_path(
    cr: cairo.Context,
    shape_type: ShapeType,
    x: float,
    y: float,
    w: float,
    h: float,
) -> None:
    if shape_type == ShapeType.RECTANGLE:
        cr.rectangle(x, y, w, h)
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
        cr.move_to(cx, y)
        cr.line_to(x + w, cy)
        cr.line_to(cx, y + h)
        cr.line_to(x, cy)
        cr.close_path()


def draw_binding_preview(
    cr: cairo.Context,
    camera: Camera,
    shape: Shape,
) -> None:
    """Highlight a shape border while an arrow endpoint hovers to bind to it."""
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
    cr.set_source_rgba(*_SELECTION_FILL)
    cr.fill_preserve()
    cr.set_source_rgba(*_BIND_PREVIEW_COLOR)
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
) -> None:
    """Draw selection outlines, resize/rotation/bend handles, and marquee box."""
    inv_zoom = 1.0 / max(camera.zoom, 1e-6)
    line_w = 1.5 * inv_zoom
    half = (_HANDLE_SIZE_PX / 2.0) * inv_zoom
    handle_fill = (0.15, 0.15, 0.16, 1.0) if dark else (1.0, 1.0, 1.0, 1.0)

    if len(selected_shapes) == 1:
        shape = selected_shapes[0]
        bounds = shape.normalized_bounds()
        x1, y1, x2, y2 = bounds
        mx = (x1 + x2) / 2.0
        my = (y1 + y2) / 2.0

        cr.save()
        if shape.rotation != 0.0:
            cr.translate(mx, my)
            cr.rotate(shape.rotation)
            cr.translate(-mx, -my)

        cr.set_source_rgba(*(_LOCKED_COLOR if shape.locked else _SELECTION_COLOR))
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

        cr.set_source_rgba(*_SELECTION_COLOR)
        cr.set_line_width(line_w)
        cr.move_to(*n_pos)
        cr.line_to(*rot_pos)
        cr.stroke()

        for name in HANDLE_NAMES:
            hx, hy = handles[name]
            cr.rectangle(hx - half, hy - half, half * 2.0, half * 2.0)
            cr.set_source_rgba(*handle_fill)
            cr.fill_preserve()
            cr.set_source_rgba(*_SELECTION_COLOR)
            cr.set_line_width(line_w)
            cr.stroke()

        rx, ry = rot_pos
        cr.arc(rx, ry, half * 1.1, 0.0, 2.0 * math.pi)
        cr.set_source_rgba(*handle_fill)
        cr.fill_preserve()
        cr.set_source_rgba(*_SELECTION_COLOR)
        cr.set_line_width(line_w)
        cr.stroke()

        if shape.type == ShapeType.ARROW:
            bx, by = bend_handle_position(shape)
            cr.arc(bx, by, half * 1.25, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(*handle_fill)
            cr.fill_preserve()
            cr.set_source_rgba(*_BEND_HANDLE_COLOR)
            cr.set_line_width(line_w * 1.2)
            cr.stroke()

    elif len(selected_shapes) > 1:
        bounds = combined_bounds(selected_shapes)
        if bounds is not None:
            x1, y1, x2, y2 = bounds
            cr.save()
            cr.set_source_rgba(*_SELECTION_COLOR)
            cr.set_line_width(line_w)
            cr.set_dash([5.0 * inv_zoom, 4.0 * inv_zoom])
            cr.rectangle(x1, y1, x2 - x1, y2 - y1)
            cr.stroke()
            cr.restore()

    if marquee_rect is not None:
        x1, y1, x2, y2 = marquee_rect
        cr.save()
        cr.rectangle(x1, y1, x2 - x1, y2 - y1)
        cr.set_source_rgba(*_SELECTION_FILL)
        cr.fill_preserve()
        cr.set_source_rgba(*_SELECTION_COLOR)
        cr.set_line_width(1.0 * inv_zoom)
        cr.set_dash([4.0 * inv_zoom, 3.0 * inv_zoom])
        cr.stroke()
        cr.restore()


class ShapeRenderCache:
    """Caches per-shape Cairo recording surfaces keyed by shape visual state."""

    def __init__(self, max_entries: int = 4096):
        self._max_entries = max_entries
        self._entries: dict[str, tuple[tuple, cairo.RecordingSurface]] = {}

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
            shape.start_arrow,
            shape.end_arrow,
        )

    def draw_cached(
        self,
        cr: cairo.Context,
        shape: Shape,
        *,
        dark: bool = False,
        assets: dict[str, bytes] | None = None,
    ) -> None:
        key = self._key(shape, dark)
        entry = self._entries.get(shape.id)
        if entry is None or entry[0] != key:
            x1, y1, x2, y2 = shape.bounding_box()
            hl_pad = max(16.0, shape.style.stroke_width * 4.0) if shape.is_highlighter else 4.0
            pad = max(hl_pad, shape.font_size * 1.2 if shape.text else 4.0)
            extents = cairo.Rectangle(x1 - pad, y1 - pad, (x2 - x1) + pad * 2.0, (y2 - y1) + pad * 2.0)
            surface = cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, extents)
            rec_cr = cairo.Context(surface)
            draw_shape(rec_cr, shape, dark=dark, assets=assets)
            if len(self._entries) >= self._max_entries:
                self._entries.clear()
            entry = (key, surface)
            self._entries[shape.id] = entry

        cr.set_source_surface(entry[1], 0.0, 0.0)
        cr.paint()

    def prune(self, live_ids: set[str]) -> None:
        stale = [sid for sid in self._entries if sid not in live_ids]
        for sid in stale:
            del self._entries[sid]

    def clear(self) -> None:
        self._entries.clear()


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
) -> None:
    """Render the full canvas scene: grid, shapes, previews, selection, draft."""
    draw_grid(cr, camera, width, height, dark=dark)

    visible = camera.visible_world_rect(width, height)

    cr.save()
    cr.scale(camera.zoom, camera.zoom)
    cr.translate(-camera.x, -camera.y)

    def _draw_one(shape: Shape) -> None:
        if editing_shape_id and shape.id == editing_shape_id:
            draw_shape(cr, shape, dark=dark, assets=assets, skip_text=True)
        elif render_cache is not None:
            render_cache.draw_cached(cr, shape, dark=dark, assets=assets)
        else:
            draw_shape(cr, shape, dark=dark, assets=assets)

    # Render frames at the bottom, highlighters next, then normal shapes on top
    for shape in shapes:
        if shape.type == ShapeType.FRAME and shape.intersects_rect(visible):
            _draw_one(shape)

    for shape in shapes:
        if shape.is_highlighter and shape.type != ShapeType.FRAME and shape.intersects_rect(visible):
            _draw_one(shape)

    for shape in shapes:
        if (
            not shape.is_highlighter
            and shape.type != ShapeType.FRAME
            and shape.intersects_rect(visible)
        ):
            _draw_one(shape)

    if binding_preview_id:
        for shape in shapes:
            if shape.id == binding_preview_id:
                draw_binding_preview(cr, camera, shape)
                break

    if draft_shape is not None:
        draw_shape(cr, draft_shape, dark=dark, alpha_multiplier=0.75)

    if snap_guides:
        draw_snap_guides(cr, camera, snap_guides)

    if eraser_trail:
        draw_eraser_trail(cr, camera, eraser_trail)

    selected_shapes = (
        [s for s in shapes if s.id in selected_ids]
        if selected_ids
        else []
    )
    if selected_shapes or marquee_rect is not None:
        draw_selection_overlay(
            cr,
            camera,
            selected_shapes,
            marquee_rect=marquee_rect,
            dark=dark,
        )

    cr.restore()
