# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent hit testing for shapes and manipulation handles."""

import math

from .geometry import (
    arrow_control_point,
    arrow_midpoint,
    distance_to_segment,
    rects_intersect,
    rotate_point,
    shape_center,
)
from .shape import Shape, ShapeType

HANDLE_NAMES = ('nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w')
ROTATE_HANDLE = 'rotate'
BEND_HANDLE = 'bend'
ROTATE_OFFSET_PX = 28.0


def _has_fill(shape: Shape) -> bool:
    fill = (shape.style.fill or '').strip().lower()
    return bool(fill) and fill != 'transparent'


def point_in_shape(
    shape: Shape,
    wx: float,
    wy: float,
    tolerance: float = 6.0,
) -> bool:
    """Return True if world point ``(wx, wy)`` hits ``shape``."""
    cx, cy = shape_center(shape)
    lx, ly = rotate_point(wx, wy, cx, cy, -shape.rotation)
    tol = tolerance + shape.style.stroke_width / 2.0

    if shape.type in (ShapeType.LINE, ShapeType.ARROW):
        x1, y1 = shape.x, shape.y
        x2, y2 = shape.x + shape.width, shape.y + shape.height
        if shape.curve_offset != 0.0:
            cx, cy = arrow_control_point(x1, y1, x2, y2, shape.curve_offset)
            steps = 16
            prev_x, prev_y = x1, y1
            for i in range(1, steps + 1):
                t = i / steps
                inv = 1.0 - t
                px = inv * inv * x1 + 2.0 * inv * t * cx + t * t * x2
                py = inv * inv * y1 + 2.0 * inv * t * cy + t * t * y2
                if distance_to_segment(lx, ly, prev_x, prev_y, px, py) <= tol:
                    return True
                prev_x, prev_y = px, py
            return False
        dist = distance_to_segment(lx, ly, x1, y1, x2, y2)
        return dist <= tol

    if shape.type == ShapeType.FREEHAND:
        pts = shape.world_points()
        if len(pts) < 2:
            return False
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            if distance_to_segment(lx, ly, ax, ay, bx, by) <= tol:
                return True
        return False

    x1, y1, x2, y2 = shape.normalized_bounds()
    filled = _has_fill(shape)

    if shape.type in (ShapeType.TEXT, ShapeType.NOTE, ShapeType.IMAGE):
        return (x1 - tol) <= lx <= (x2 + tol) and (y1 - tol) <= ly <= (y2 + tol)

    if shape.type == ShapeType.FRAME:
        # Hit frame edge or title strip above top-left corner
        in_title = (x1 - tol) <= lx <= min(x2, x1 + 140.0) and (y1 - 24.0 - tol) <= ly <= (y1 + tol)
        on_edge = (
            (x1 - tol) <= lx <= (x2 + tol)
            and (y1 - tol) <= ly <= (y2 + tol)
            and (abs(lx - x1) <= tol or abs(lx - x2) <= tol or abs(ly - y1) <= tol or abs(ly - y2) <= tol)
        )
        return in_title or on_edge

    if shape.type == ShapeType.RECTANGLE:
        in_outer = (x1 - tol) <= lx <= (x2 + tol) and (y1 - tol) <= ly <= (y2 + tol)
        if not in_outer:
            return False
        if filled:
            return True
        near_edge = (
            abs(lx - x1) <= tol
            or abs(lx - x2) <= tol
            or abs(ly - y1) <= tol
            or abs(ly - y2) <= tol
        )
        return near_edge

    if shape.type == ShapeType.ELLIPSE:
        rx = (x2 - x1) / 2.0
        ry = (y2 - y1) / 2.0
        if rx <= 0.0 or ry <= 0.0:
            return False
        dx = lx - (x1 + rx)
        dy = ly - (y1 + ry)
        norm_outer = (dx / (rx + tol)) ** 2 + (dy / (ry + tol)) ** 2
        if norm_outer > 1.0:
            return False
        if filled:
            return True
        irx = max(0.0, rx - tol)
        iry = max(0.0, ry - tol)
        if irx == 0.0 or iry == 0.0:
            return True
        norm_inner = (dx / irx) ** 2 + (dy / iry) ** 2
        return norm_inner >= 1.0

    if shape.type == ShapeType.DIAMOND:
        mx = (x1 + x2) / 2.0
        my = (y1 + y2) / 2.0
        verts = ((mx, y1), (x2, my), (mx, y2), (x1, my))
        for i in range(4):
            ax, ay = verts[i]
            bx, by = verts[(i + 1) % 4]
            if distance_to_segment(lx, ly, ax, ay, bx, by) <= tol:
                return True
        if filled:
            rx = (x2 - x1) / 2.0
            ry = (y2 - y1) / 2.0
            if rx > 0.0 and ry > 0.0:
                return (abs(lx - mx) / rx + abs(ly - my) / ry) <= 1.0
        return False

    return False


def hit_test_shapes(
    shapes: list[Shape],
    wx: float,
    wy: float,
    tolerance: float = 6.0,
) -> Shape | None:
    """Return the topmost shape hit by ``(wx, wy)``, or ``None``."""
    for shape in reversed(shapes):
        if point_in_shape(shape, wx, wy, tolerance=tolerance):
            return shape
    return None


def shapes_in_marquee(
    shapes: list[Shape],
    rect: tuple[float, float, float, float],
) -> list[Shape]:
    """Return all shapes whose bounding box intersects ``rect``."""
    return [shape for shape in shapes if rects_intersect(shape.bounding_box(), rect)]


def selection_handles(
    bounds: tuple[float, float, float, float],
    zoom: float,
    rotation: float = 0.0,
) -> dict[str, tuple[float, float]]:
    """Return world positions for the 8 resize handles and rotation handle."""
    x1, y1, x2, y2 = bounds
    mx = (x1 + x2) / 2.0
    my = (y1 + y2) / 2.0
    rot_offset = ROTATE_OFFSET_PX / max(zoom, 1e-6)

    raw = {
        'nw': (x1, y1),
        'n': (mx, y1),
        'ne': (x2, y1),
        'e': (x2, my),
        'se': (x2, y2),
        's': (mx, y2),
        'sw': (x1, y2),
        'w': (x1, my),
        ROTATE_HANDLE: (mx, y1 - rot_offset),
    }
    if rotation == 0.0:
        return raw
    return {name: rotate_point(px, py, mx, my, rotation) for name, (px, py) in raw.items()}


def bend_handle_position(shape: Shape) -> tuple[float, float]:
    """Return world coordinates of the midpoint bend handle for an arrow."""
    return arrow_midpoint(
        shape.x,
        shape.y,
        shape.x + shape.width,
        shape.y + shape.height,
        shape.curve_offset,
    )


def hit_test_bend_handle(
    shape: Shape,
    wx: float,
    wy: float,
    zoom: float,
    radius_px: float = 10.0,
) -> bool:
    """Return True if ``(wx, wy)`` hits the arrow's bend handle."""
    if shape.type != ShapeType.ARROW:
        return False
    bx, by = bend_handle_position(shape)
    return math.hypot(wx - bx, wy - by) <= radius_px / max(zoom, 1e-6)


def hit_test_handle(
    bounds: tuple[float, float, float, float],
    wx: float,
    wy: float,
    zoom: float,
    rotation: float = 0.0,
    radius_px: float = 8.0,
) -> str | None:
    """Return the name of the handle under ``(wx, wy)``, or ``None``."""
    radius = radius_px / max(zoom, 1e-6)
    handles = selection_handles(bounds, zoom, rotation=rotation)
    for name, (hx, hy) in handles.items():
        if math.hypot(wx - hx, wy - hy) <= radius:
            return name
    return None
