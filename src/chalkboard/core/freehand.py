# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent freehand stroke simplification and smoothing."""

Point = tuple[float, float]


def simplify_points(points: list[Point], epsilon: float = 1.5) -> list[Point]:
    """Simplify a polyline using the Ramer-Douglas-Peucker algorithm."""
    if len(points) <= 2 or epsilon <= 0.0:
        return list(points)

    from .geometry import distance_to_segment

    start = points[0]
    end = points[-1]
    max_dist = -1.0
    split_idx = 0

    for idx in range(1, len(points) - 1):
        px, py = points[idx]
        dist = distance_to_segment(px, py, start[0], start[1], end[0], end[1])
        if dist > max_dist:
            max_dist = dist
            split_idx = idx

    if max_dist > epsilon:
        left = simplify_points(points[: split_idx + 1], epsilon)
        right = simplify_points(points[split_idx:], epsilon)
        return left[:-1] + right

    return [start, end]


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
