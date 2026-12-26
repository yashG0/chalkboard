# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent freehand stroke simplification, pressure, and smoothing."""

Point = tuple[float, float]


def simplify_points(points: list[Point], epsilon: float = 0.8) -> list[Point]:
    """Simplify a polyline using the Ramer-Douglas-Peucker algorithm."""
    simplified, _ = simplify_points_with_pressures(points, None, epsilon=epsilon)
    return simplified


def simplify_points_with_pressures(
    points: list[Point],
    pressures: list[float] | None = None,
    epsilon: float = 0.8,
) -> tuple[list[Point], list[float]]:
    """Simplify a polyline while keeping aligned pressure samples intact."""
    n = len(points)
    has_pressures = pressures is not None and len(pressures) == n
    if n <= 2 or epsilon <= 0.0:
        return list(points), (list(pressures) if has_pressures else [])

    from .geometry import distance_to_segment

    # Iterative RDP to avoid recursion depth issues on very long strokes
    keep = [False] * n
    keep[0] = True
    keep[n - 1] = True
    stack: list[tuple[int, int]] = [(0, n - 1)]

    while stack:
        start_idx, end_idx = stack.pop()
        if end_idx - start_idx <= 1:
            continue
        sx, sy = points[start_idx]
        ex, ey = points[end_idx]
        max_dist = -1.0
        split_idx = -1
        for idx in range(start_idx + 1, end_idx):
            px, py = points[idx]
            dist = distance_to_segment(px, py, sx, sy, ex, ey)
            if dist > max_dist:
                max_dist = dist
                split_idx = idx
        if max_dist > epsilon and split_idx != -1:
            keep[split_idx] = True
            stack.append((start_idx, split_idx))
            stack.append((split_idx, end_idx))

    out_pts = [points[i] for i in range(n) if keep[i]]
    out_press = [pressures[i] for i in range(n) if keep[i]] if has_pressures else []
    return out_pts, out_press


def points_bounds(points: list[Point]) -> tuple[float, float, float, float]:
    """Return ``(min_x, min_y, max_x, max_y)`` enclosing ``points``."""
    if not points:
        return (0.0, 0.0, 0.0, 0.0)
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def smooth_midpoint_curves(points: list[Point]) -> list[tuple[Point, Point]]:
    """Return ``(control, end)`` quadratic Bezier segments for smooth drawing.

    The caller should start the path at ``points[0]`` and draw a quadratic
    curve through each returned ``(control, end)`` pair.
    """
    n = len(points)
    if n < 2:
        return []
    if n == 2:
        return [(points[0], points[1])]

    segments: list[tuple[Point, Point]] = []
    for i in range(1, n - 1):
        cx, cy = points[i]
        nx, ny = points[i + 1]
        mid = ((cx + nx) / 2.0, (cy + ny) / 2.0)
        segments.append(((cx, cy), mid))
    segments.append((points[-1], points[-1]))
    return segments


def pressure_stroke_width(base_width: float, pressure: float) -> float:
    """Map normalized stylus pressure ``[0, 1]`` to an expressive stroke width."""
    clamped = max(0.0, min(1.0, pressure))
    return max(0.5, base_width * (0.35 + 1.15 * clamped))


def has_variable_pressure(pressures: list[float], tolerance: float = 0.02) -> bool:
    """Return True if ``pressures`` contains meaningfully varying samples."""
    if len(pressures) < 2:
        return False
    return (max(pressures) - min(pressures)) > tolerance
