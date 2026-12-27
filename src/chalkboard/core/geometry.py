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


def arrow_control_point(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    curve_offset: float,
) -> tuple[float, float]:
    """Return the quadratic Bezier control point for a curved arrow."""
    mx = (x1 + x2) / 2.0
    my = (y1 + y2) / 2.0
    if curve_offset == 0.0:
        return (mx, my)
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    if length == 0.0:
        return (mx, my)
    # Unit normal perpendicular to chord
    nx = -dy / length
    ny = dx / length
    return (mx + nx * curve_offset, my + ny * curve_offset)


def arrow_midpoint(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    curve_offset: float,
) -> tuple[float, float]:
    """Return the point at ``t = 0.5`` on the arrow's quadratic Bezier curve."""
    cx, cy = arrow_control_point(x1, y1, x2, y2, curve_offset)
    return (
        0.25 * x1 + 0.5 * cx + 0.25 * x2,
        0.25 * y1 + 0.5 * cy + 0.25 * y2,
    )


def project_curve_offset(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    px: float,
    py: float,
) -> float:
    """Compute signed ``curve_offset`` placing the curve midpoint near ``(px, py)``."""
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    if length == 0.0:
        return 0.0
    mx = (x1 + x2) / 2.0
    my = (y1 + y2) / 2.0
    nx = -dy / length
    ny = dx / length
    # Midpoint moves by 0.5 * curve_offset along normal, so multiply projection by 2
    return ((px - mx) * nx + (py - my) * ny) * 2.0


def anchor_point_toward(
    target: Shape,
    toward_x: float,
    toward_y: float,
    gap: float = 4.0,
) -> tuple[float, float]:
    """Return a point on ``target``'s border facing ``(toward_x, toward_y)``."""
    cx, cy = shape_center(target)
    lx, ly = rotate_point(toward_x, toward_y, cx, cy, -target.rotation)
    dx = lx - cx
    dy = ly - cy
    if dx == 0.0 and dy == 0.0:
        return (cx, cy)

    x1, y1, x2, y2 = target.normalized_bounds()
    rx = max(1.0, (x2 - x1) / 2.0)
    ry = max(1.0, (y2 - y1) / 2.0)

    if target.type == ShapeType.ELLIPSE:
        denom = math.hypot(dx / rx, dy / ry)
        t = 1.0 / denom if denom > 0.0 else 0.0
    elif target.type == ShapeType.DIAMOND:
        denom = abs(dx) / rx + abs(dy) / ry
        t = 1.0 / denom if denom > 0.0 else 0.0
    elif target.type == ShapeType.CYLINDER:
        w = x2 - x1
        h = y2 - y1
        cap_ry = max(2.0, min(h * 0.18, w * 0.16))
        body_half_h = max(0.0, ry - cap_ry)
        tx = rx / abs(dx) if dx != 0.0 else float('inf')
        # Check whether the ray hits the vertical sides before entering the curved caps
        hit_y = abs(dy) * tx if tx != float('inf') else float('inf')
        if hit_y <= body_half_h:
            t = tx
        else:
            # Intersect with top/bottom cap ellipse centered at ±body_half_h
            sy = body_half_h if dy >= 0.0 else -body_half_h
            a = (dx / rx) ** 2 + (dy / cap_ry) ** 2
            b = -2.0 * sy * dy / (cap_ry ** 2)
            c = (sy / cap_ry) ** 2 - 1.0
            disc = max(0.0, b * b - 4.0 * a * c)
            t = (-b + math.sqrt(disc)) / (2.0 * a) if a > 0.0 else 0.0
    else:
        tx = rx / abs(dx) if dx != 0.0 else float('inf')
        ty = ry / abs(dy) if dy != 0.0 else float('inf')
        t = min(tx, ty)

    dist = math.hypot(dx * t, dy * t)
    if dist > 0.0 and gap > 0.0:
        t *= (dist + gap) / dist

    bx = cx + dx * t
    by = cy + dy * t
    return rotate_point(bx, by, cx, cy, target.rotation)


def compute_connector_endpoints(
    start_shape: Shape,
    end_shape: Shape,
    gap: float = 4.0,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Compute clean tldraw-style border endpoints between two bound shapes.

    When two unrotated shapes sit cleanly side-by-side (overlapping Y spans) or
    stacked (overlapping X spans), connect straight across the overlap midline
    instead of slanting awkwardly between mismatched centers.
    """
    if start_shape.rotation == 0.0 and end_shape.rotation == 0.0:
        ax1, ay1, ax2, ay2 = start_shape.normalized_bounds()
        bx1, by1, bx2, by2 = end_shape.normalized_bounds()
        ov_y1, ov_y2 = max(ay1, by1), min(ay2, by2)
        ov_x1, ov_x2 = max(ax1, bx1), min(ax2, bx2)

        # Side-by-side horizontal overlap -> straight horizontal connector
        if ov_y2 - ov_y1 >= 4.0 and (ax2 <= bx1 or bx2 <= ax1):
            mid_y = (ov_y1 + ov_y2) / 2.0
            if ax2 <= bx1:
                aim_s = (bx1, mid_y)
                aim_e = (ax2, mid_y)
            else:
                aim_s = (bx2, mid_y)
                aim_e = (ax1, mid_y)
            # Only use straight midline when it hits inside both shapes' Y spans
            if (ay1 <= mid_y <= ay2) and (by1 <= mid_y <= by2):
                s_pt = anchor_point_toward(start_shape, aim_s[0], aim_s[1], gap=gap)
                e_pt = anchor_point_toward(end_shape, aim_e[0], aim_e[1], gap=gap)
                # Snap exact axis-aligned Y for crisp horizontal lines on box/cylinder shapes
                if start_shape.type in (ShapeType.RECTANGLE, ShapeType.CYLINDER):
                    s_pt = ((ax2 + gap) if ax2 <= bx1 else (ax1 - gap), mid_y)
                if end_shape.type in (ShapeType.RECTANGLE, ShapeType.CYLINDER):
                    e_pt = ((bx1 - gap) if ax2 <= bx1 else (bx2 + gap), mid_y)
                return (s_pt, e_pt)

        # Stacked vertical overlap -> straight vertical connector
        if ov_x2 - ov_x1 >= 4.0 and (ay2 <= by1 or by2 <= ay1):
            mid_x = (ov_x1 + ov_x2) / 2.0
            if ay2 <= by1:
                aim_s = (mid_x, by1)
                aim_e = (mid_x, ay2)
            else:
                aim_s = (mid_x, by2)
                aim_e = (mid_x, ay1)
            if (ax1 <= mid_x <= ax2) and (bx1 <= mid_x <= bx2):
                s_pt = anchor_point_toward(start_shape, aim_s[0], aim_s[1], gap=gap)
                e_pt = anchor_point_toward(end_shape, aim_e[0], aim_e[1], gap=gap)
                if start_shape.type in (ShapeType.RECTANGLE, ShapeType.CYLINDER):
                    s_pt = (mid_x, (ay2 + gap) if ay2 <= by1 else (ay1 - gap))
                if end_shape.type in (ShapeType.RECTANGLE, ShapeType.CYLINDER):
                    e_pt = (mid_x, (by1 - gap) if ay2 <= by1 else (by2 + gap))
                return (s_pt, e_pt)

    sc = shape_center(start_shape)
    ec = shape_center(end_shape)
    return (
        anchor_point_toward(start_shape, ec[0], ec[1], gap=gap),
        anchor_point_toward(end_shape, sc[0], sc[1], gap=gap),
    )
