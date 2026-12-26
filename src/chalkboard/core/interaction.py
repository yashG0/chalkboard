# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent constraint and camera-fitting helpers for fluid interaction."""

import math

from .camera import Camera
from .geometry import combined_bounds
from .shape import Shape


def constrain_box_delta(dw: float, dh: float) -> tuple[float, float]:
    """Constrain a drag delta to a 1:1 square while preserving quadrant signs."""
    size = max(abs(dw), abs(dh))
    sx = -1.0 if dw < 0 else 1.0
    sy = -1.0 if dh < 0 else 1.0
    return (sx * size, sy * size)


def constrain_angle_delta(dw: float, dh: float, step_degrees: float = 45.0) -> tuple[float, float]:
    """Snap a line/arrow vector to the nearest ``step_degrees`` increment."""
    length = math.hypot(dw, dh)
    if length == 0.0:
        return (0.0, 0.0)
    step = math.radians(step_degrees)
    angle = round(math.atan2(dh, dw) / step) * step
    return (math.cos(angle) * length, math.sin(angle) * length)


def fit_camera_to_shapes(
    shapes: list[Shape],
    viewport_width: float,
    viewport_height: float,
    *,
    padding_px: float = 64.0,
    min_zoom: float = 0.1,
    max_zoom: float = 2.0,
) -> Camera | None:
    """Return a target ``Camera`` framing ``shapes`` inside the viewport."""
    bounds = combined_bounds(shapes)
    if bounds is None or viewport_width <= 0 or viewport_height <= 0:
        return None
    x1, y1, x2, y2 = bounds
    world_w = max(1.0, x2 - x1)
    world_h = max(1.0, y2 - y1)
    avail_w = max(32.0, viewport_width - padding_px * 2.0)
    avail_h = max(32.0, viewport_height - padding_px * 2.0)
    zoom = min(avail_w / world_w, avail_h / world_h)
    zoom = max(min_zoom, min(max_zoom, zoom))

    cx = (x1 + x2) / 2.0
    cy = (y1 + y2) / 2.0
    cam = Camera(zoom=zoom, min_zoom=min_zoom, max_zoom=max(max_zoom, 10.0))
    cam.center_on(cx, cy, viewport_width, viewport_height)
    return cam


def ease_out_cubic(t: float) -> float:
    """Smooth deceleration curve for camera transitions (``t`` in ``[0, 1]``)."""
    t = max(0.0, min(1.0, t))
    inv = 1.0 - t
    return 1.0 - inv * inv * inv


def edge_autoscroll_velocity(
    pointer_x: float,
    pointer_y: float,
    width: float,
    height: float,
    *,
    margin: float = 40.0,
    max_speed: float = 16.0,
) -> tuple[float, float]:
    """Return screen-space pan velocity when dragging near viewport edges."""
    vx = 0.0
    vy = 0.0
    if pointer_x < margin:
        vx = ((margin - pointer_x) / margin) * max_speed
    elif pointer_x > width - margin:
        vx = -((pointer_x - (width - margin)) / margin) * max_speed
    if pointer_y < margin:
        vy = ((margin - pointer_y) / margin) * max_speed
    elif pointer_y > height - margin:
        vy = -((pointer_y - (height - margin)) / margin) * max_speed
    return (vx, vy)


SHAPE_TEXT_PADDING = 10.0


def shape_text_font_size(shape: Shape) -> float:
    """Return the effective font size used inside box/label shapes."""
    from .shape import ShapeType

    if shape.type == ShapeType.TEXT:
        return shape.font_size
    if shape.type == ShapeType.ARROW:
        return max(12.0, shape.font_size - 4.0)
    return max(10.0, shape.font_size - 2.0)


def shape_text_inner_rect(
    shape: Shape,
    padding: float = SHAPE_TEXT_PADDING,
) -> tuple[float, float, float, float]:
    """Return world ``(x, y, width, height)`` of the text area inside ``shape``."""
    x1, y1, x2, y2 = shape.normalized_bounds()
    w = x2 - x1
    h = y2 - y1
    pad_x = min(padding, max(0.0, w * 0.1))
    pad_y = min(padding, max(0.0, h * 0.1))
    return (
        x1 + pad_x,
        y1 + pad_y,
        max(20.0, w - pad_x * 2.0),
        max(20.0, h - pad_y * 2.0),
    )


def compute_shape_text_height(
    shape: Shape,
    text: str,
    padding: float = SHAPE_TEXT_PADDING,
) -> float:
    """Compute signed height needed for wrapped ``text`` inside ``shape``."""
    if not text:
        return shape.height
    font_size = shape_text_font_size(shape)
    inner_w = max(40.0, abs(shape.width) - padding * 2.0)
    est_chars_per_line = max(4, int(inner_w / max(6.0, font_size * 0.56)))
    line_count = 0
    for part in text.split('\n'):
        if not part:
            line_count += 1
        else:
            line_count += max(1, math.ceil(len(part) / est_chars_per_line))
    needed_h = line_count * font_size * 1.38 + padding * 2.0 + 4.0
    if abs(shape.height) >= needed_h:
        return shape.height
    return math.copysign(needed_h, shape.height if shape.height else 1.0)


def editor_screen_rect(
    shape_rect: tuple[float, float, float, float],
    camera: Camera,
    font_size: float,
) -> tuple[float, float, float, float, float]:
    """Map a world text rect to ``(sx, sy, sw, sh, font_px)`` at any zoom."""
    rx, ry, rw, rh = shape_rect
    sx, sy = camera.world_to_screen(rx, ry)
    sw = max(24.0, rw * camera.zoom)
    sh = max(24.0, rh * camera.zoom)
    font_px = max(8.0, font_size * camera.zoom)
    return (sx, sy, sw, sh, font_px)
