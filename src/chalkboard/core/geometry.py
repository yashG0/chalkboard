# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent 2D geometry helpers."""

import math

from .shape import Shape, ShapeType


def rotate_point(
    px: float,
    py: float,
    cx: float,
    cy: float,
    angle: float,
) -> tuple[float, float]:
    """Rotate ``(px, py)`` around ``(cx, cy)`` by ``angle`` radians."""
    if angle == 0.0:
        return (px, py)
    cos_a = math.cos(angle)
    sin_a = math.sin(angle)
    dx = px - cx
    dy = py - cy
    return (
        cx + dx * cos_a - dy * sin_a,
        cy + dx * sin_a + dy * cos_a,
    )


def distance_to_segment(
    px: float,
    py: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> float:
    """Return shortest Euclidean distance from point ``P`` to segment ``AB``."""
    dx = x2 - x1
    dy = y2 - y1
    len_sq = dx * dx + dy * dy
    if len_sq == 0.0:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / len_sq
    t = max(0.0, min(1.0, t))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def shape_center(shape: Shape) -> tuple[float, float]:
    """Return the geometric center of ``shape`` in world coordinates."""
    min_x, min_y, max_x, max_y = shape.normalized_bounds()
    return ((min_x + max_x) / 2.0, (min_y + max_y) / 2.0)


def normalize_rect(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> tuple[float, float, float, float]:
    """Return ``(min_x, min_y, max_x, max_y)`` for two opposite corners."""
    return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))


def rects_intersect(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
) -> bool:
    """Return True if two axis-aligned rects overlap."""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    return not (ax2 < bx1 or ax1 > bx2 or ay2 < by1 or ay1 > by2)


def combined_bounds(shapes: list[Shape]) -> tuple[float, float, float, float] | None:
    """Return the axis-aligned bounds enclosing all ``shapes``."""
    if not shapes:
        return None
    xs1: list[float] = []
    ys1: list[float] = []
    xs2: list[float] = []
    ys2: list[float] = []
    for s in shapes:
        x1, y1, x2, y2 = s.normalized_bounds()
        xs1.append(x1)
        ys1.append(y1)
        xs2.append(x2)
        ys2.append(y2)
    return (min(xs1), min(ys1), max(xs2), max(ys2))


def apply_resize_to_bounds(
    bounds: tuple[float, float, float, float],
    handle: str,
    dx: float,
    dy: float,
    min_size: float = 4.0,
) -> tuple[float, float, float, float]:
    """Resize ``bounds`` by moving ``handle`` by world delta ``(dx, dy)``."""
    x1, y1, x2, y2 = bounds
    if 'w' in handle:
        x1 = min(x1 + dx, x2 - min_size)
    if 'e' in handle:
        x2 = max(x2 + dx, x1 + min_size)
    if 'n' in handle:
        y1 = min(y1 + dy, y2 - min_size)
    if 's' in handle:
        y2 = max(y2 + dy, y1 + min_size)
    return (x1, y1, x2, y2)


def set_shape_bounds(
    shape: Shape,
    bounds: tuple[float, float, float, float],
) -> None:
    """Assign normalized ``(min_x, min_y, max_x, max_y)`` to ``shape``."""
    x1, y1, x2, y2 = bounds
    if shape.type == ShapeType.LINE:
        # Preserve original direction when scaling a line.
        flip_x = shape.width < 0
        flip_y = shape.height < 0
        shape.x = x2 if flip_x else x1
        shape.y = y2 if flip_y else y1
        shape.width = (x1 - x2) if flip_x else (x2 - x1)
        shape.height = (y1 - y2) if flip_y else (y2 - y1)
    else:
        shape.x = x1
        shape.y = y1
        shape.width = x2 - x1
        shape.height = y2 - y1
