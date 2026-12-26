# SPDX-License-Identifier: GPL-3.0-or-later
"""Cairo-based scene renderer for shapes and adaptive background grid."""

import math

import cairo

from ..core.camera import Camera
from ..core.shape import Shape, ShapeType
from ..core.style import parse_hex_color
from .grid import draw_grid

_DEFAULT_DARK_STROKE = (0.94, 0.94, 0.95, 1.0)
_DEFAULT_LIGHT_HEX = {'#222222', '#222', '#1e1e1e', '#000000', '#000'}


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


def render_scene(
    cr: cairo.Context,
    camera: Camera,
    shapes: list[Shape],
    width: float,
    height: float,
    *,
    dark: bool = False,
    draft_shape: Shape | None = None,
) -> None:
    """Render the full canvas scene: grid, visible shapes, and active draft."""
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

    cr.restore()
