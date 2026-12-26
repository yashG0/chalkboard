# SPDX-License-Identifier: GPL-3.0-or-later
"""Cairo + Pango scene renderer for shapes, selection overlays, and grid."""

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
from ..core.freehand import smooth_midpoint_curves
from ..core.geometry import combined_bounds, shape_center
from ..core.hit_test import HANDLE_NAMES, ROTATE_HANDLE, selection_handles
from ..core.shape import Shape, ShapeType
from ..core.style import StrokeStyle, parse_hex_color
from .grid import draw_grid

_DEFAULT_DARK_STROKE = (0.94, 0.94, 0.95, 1.0)
_DEFAULT_LIGHT_HEX = {'#222222', '#222', '#1e1e1e', '#000000', '#000'}
_SELECTION_COLOR = (0.208, 0.518, 0.894, 1.0)  # Adwaita blue #3584e4
_SELECTION_FILL = (0.208, 0.518, 0.894, 0.12)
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


def _draw_freehand(cr: cairo.Context, shape: Shape) -> None:
    pts = shape.world_points()
    if len(pts) < 2:
        return
    cr.move_to(*pts[0])
    cur_x, cur_y = pts[0]
    for (cx, cy), (ex, ey) in smooth_midpoint_curves(pts):
        # Convert quadratic Bezier (cur, ctrl, end) to cubic Bezier for Cairo
        c1x = cur_x + (2.0 / 3.0) * (cx - cur_x)
        c1y = cur_y + (2.0 / 3.0) * (cy - cur_y)
        c2x = ex + (2.0 / 3.0) * (cx - ex)
        c2y = ey + (2.0 / 3.0) * (cy - ey)
        cr.curve_to(c1x, c1y, c2x, c2y, ex, ey)
        cur_x, cur_y = ex, ey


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


def draw_shape(
    cr: cairo.Context,
    shape: Shape,
    *,
    dark: bool = False,
    alpha_multiplier: float = 1.0,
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
            cr.line_to(x2, y2)
            cr.stroke()
            if shape.end_arrow == 'arrow':
                _draw_arrowhead(cr, x2, y2, x1, y1, shape.style.stroke_width)
            if shape.start_arrow == 'arrow':
                _draw_arrowhead(cr, x1, y1, x2, y2, shape.style.stroke_width)
        cr.restore()
        return

    if shape.type == ShapeType.FREEHAND:
        if stroke_rgba is not None and shape.style.stroke_width > 0:
            r, g, b, a = stroke_rgba
            cr.set_source_rgba(r, g, b, a * opacity)
            _draw_freehand(cr, shape)
            cr.stroke()
        cr.restore()
        return

    min_x, min_y, max_x, max_y = shape.normalized_bounds()
    w = max_x - min_x
    h = max_y - min_y
    if w <= 0.0 and h <= 0.0:
        cr.restore()
        return

    _build_box_path(cr, shape.type, min_x, min_y, w, h)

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
        cr.stroke()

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


def draw_selection_overlay(
    cr: cairo.Context,
    camera: Camera,
    selected_shapes: list[Shape],
    *,
    marquee_rect: tuple[float, float, float, float] | None = None,
    dark: bool = False,
) -> None:
    """Draw selection outlines, resize/rotation handles, and marquee box."""
    inv_zoom = 1.0 / max(camera.zoom, 1e-6)
    line_w = 1.5 * inv_zoom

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

        cr.set_source_rgba(*_SELECTION_COLOR)
        cr.set_line_width(line_w)
        cr.rectangle(x1, y1, x2 - x1, y2 - y1)
        cr.stroke()
        cr.restore()

        handles = selection_handles(bounds, camera.zoom, rotation=shape.rotation)
        n_pos = handles['n']
        rot_pos = handles[ROTATE_HANDLE]

        cr.set_source_rgba(*_SELECTION_COLOR)
        cr.set_line_width(line_w)
        cr.move_to(*n_pos)
        cr.line_to(*rot_pos)
        cr.stroke()

        half = (_HANDLE_SIZE_PX / 2.0) * inv_zoom
        handle_fill = (0.15, 0.15, 0.16, 1.0) if dark else (1.0, 1.0, 1.0, 1.0)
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
        return (
            dark,
            shape.type.value,
            shape.x,
            shape.y,
            shape.width,
            shape.height,
            shape.rotation,
            style.stroke,
            style.fill,
            style.stroke_width,
            style.opacity,
            style.stroke_style.value,
            pts_key,
            shape.text,
            shape.font_size,
            shape.start_arrow,
            shape.end_arrow,
        )

    def draw_cached(self, cr: cairo.Context, shape: Shape, *, dark: bool = False) -> None:
        key = self._key(shape, dark)
        entry = self._entries.get(shape.id)
        if entry is None or entry[0] != key:
            x1, y1, x2, y2 = shape.bounding_box()
            pad = max(8.0, shape.font_size * 0.5 if shape.type == ShapeType.TEXT else 4.0)
            extents = cairo.Rectangle(x1 - pad, y1 - pad, (x2 - x1) + pad * 2.0, (y2 - y1) + pad * 2.0)
            surface = cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, extents)
            rec_cr = cairo.Context(surface)
            draw_shape(rec_cr, shape, dark=dark)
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
) -> None:
    """Render the full canvas scene: grid, visible shapes, selection, and draft."""
    draw_grid(cr, camera, width, height, dark=dark)

    visible = camera.visible_world_rect(width, height)

    cr.save()
    cr.scale(camera.zoom, camera.zoom)
    cr.translate(-camera.x, -camera.y)

    for shape in shapes:
        if shape.intersects_rect(visible):
            if render_cache is not None:
                render_cache.draw_cached(cr, shape, dark=dark)
            else:
                draw_shape(cr, shape, dark=dark)

    if draft_shape is not None:
        draw_shape(cr, draft_shape, dark=dark, alpha_multiplier=0.75)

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
