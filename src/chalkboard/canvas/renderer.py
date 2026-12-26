# SPDX-License-Identifier: GPL-3.0-or-later
"""Cairo-based scene renderer for shapes, selection overlays, and grid."""

import math

import cairo

from ..core.camera import Camera
from ..core.geometry import combined_bounds, shape_center
from ..core.hit_test import HANDLE_NAMES, ROTATE_HANDLE, selection_handles
from ..core.shape import Shape, ShapeType
from ..core.style import parse_hex_color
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

    if shape.type == ShapeType.LINE:
        cr.move_to(shape.x, shape.y)
        cr.line_to(shape.x + shape.width, shape.y + shape.height)
        if stroke_rgba is not None and shape.style.stroke_width > 0:
            r, g, b, a = stroke_rgba
            cr.set_source_rgba(r, g, b, a * opacity)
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

        # Stem connecting top-center to rotation handle
        cr.set_source_rgba(*_SELECTION_COLOR)
        cr.set_line_width(line_w)
        cr.move_to(*n_pos)
        cr.line_to(*rot_pos)
        cr.stroke()

        # Resize square handles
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

        # Rotation circular handle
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
) -> None:
    """Render the full canvas scene: grid, visible shapes, selection, and draft."""
    draw_grid(cr, camera, width, height, dark=dark)

    visible = camera.visible_world_rect(width, height)

    cr.save()
    cr.scale(camera.zoom, camera.zoom)
    cr.translate(-camera.x, -camera.y)

    for shape in shapes:
        if shape.intersects_rect(visible):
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
