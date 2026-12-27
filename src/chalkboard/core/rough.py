# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent deterministic hand-drawn (sketchy) path generator."""

import math
import random

Point = tuple[float, float]


def _overshoot_line_paths(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    seed: int,
    *,
    roughness: float = 1.4,
    overshoot: bool = False,
) -> list[list[Point]]:
    """Generate two smooth, organic hand-drawn passes along a segment."""
    rng = random.Random(seed)
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    if length < 1.0:
        return [[(x1, y1), (x2, y2)]]

    tx = dx / length
    ty = dy / length
    nx = -ty
    ny = tx

    # Gentle, length-proportional bow (smooth human wrist arc, no sharp zig-zags)
    max_bow = min(5.0, max(0.8, length * 0.022)) * roughness
    end_jitter = min(2.2, max(0.4, length * 0.01)) * roughness
    ext_max = min(4.2, max(0.6, length * 0.028)) * roughness if overshoot else 0.0
    steps = max(6, min(14, int(length / 26.0) + 5))

    paths: list[list[Point]] = []
    scale = 1.0
    bow_1 = rng.uniform(-max_bow, max_bow) * scale
    bow_2 = rng.uniform(-max_bow * 0.35, max_bow * 0.35) * scale
    phase = rng.uniform(0.0, 2.0 * math.pi)
    start_ext = rng.uniform(-ext_max * 0.35, ext_max) if overshoot else rng.uniform(-end_jitter * 0.3, end_jitter * 0.3)
    end_ext = rng.uniform(-ext_max * 0.35, ext_max) if overshoot else rng.uniform(-end_jitter * 0.3, end_jitter * 0.3)
    start_off = rng.uniform(-end_jitter, end_jitter) * scale
    end_off = rng.uniform(-end_jitter, end_jitter) * scale

    sx = x1 - tx * start_ext
    sy = y1 - ty * start_ext
    ex = x2 + tx * end_ext
    ey = y2 + ty * end_ext
    sdx = ex - sx
    sdy = ey - sy

    pts: list[Point] = []
    for i in range(steps + 1):
        t = i / steps
        px = sx + sdx * t
        py = sy + sdy * t
        # Linear blend between endpoint offsets + smooth single/double sine bow
        base = start_off * (1.0 - t) + end_off * t
        envelope = math.sin(t * math.pi)
        drift = bow_1 * envelope + bow_2 * math.sin(2.0 * t * math.pi + phase) * envelope
        off = base + drift
        pts.append((px + nx * off, py + ny * off))
    paths.append(pts)
    return paths


def sketchy_line_paths(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    seed: int,
    roughness: float = 1.4,
) -> list[list[Point]]:
    """Return two smooth, organically bowed polylines for a hand-drawn line."""
    return _overshoot_line_paths(x1, y1, x2, y2, seed, roughness=roughness, overshoot=False)


def sketchy_rect_paths(
    x: float,
    y: float,
    w: float,
    h: float,
    seed: int,
    roughness: float = 1.4,
) -> list[list[Point]]:
    """Return smooth sketchy strokes for the 4 edges of a rectangle with subtle corner overshoot."""
    edges = (
        (x, y, x + w, y),
        (x + w, y, x + w, y + h),
        (x + w, y + h, x, y + h),
        (x, y + h, x, y),
    )
    paths: list[list[Point]] = []
    for idx, (x1, y1, x2, y2) in enumerate(edges):
        paths.extend(
            _overshoot_line_paths(x1, y1, x2, y2, seed + idx * 97, roughness=roughness, overshoot=True)
        )
    return paths


def sketchy_diamond_paths(
    x: float,
    y: float,
    w: float,
    h: float,
    seed: int,
    roughness: float = 1.4,
) -> list[list[Point]]:
    """Return smooth sketchy strokes for the 4 edges of a diamond with subtle corner overshoot."""
    mx = x + w / 2.0
    my = y + h / 2.0
    edges = (
        (mx, y, x + w, my),
        (x + w, my, mx, y + h),
        (mx, y + h, x, my),
        (x, my, mx, y),
    )
    paths: list[list[Point]] = []
    for idx, (x1, y1, x2, y2) in enumerate(edges):
        paths.extend(
            _overshoot_line_paths(x1, y1, x2, y2, seed + idx * 131, roughness=roughness, overshoot=True)
        )
    return paths


def sketchy_cylinder_paths(
    x: float,
    y: float,
    w: float,
    h: float,
    seed: int,
    roughness: float = 1.4,
) -> list[list[Point]]:
    """Return smooth sketchy strokes for a database cylinder (top cap, sides, bottom arc)."""
    if w <= 0.0 or h <= 0.0:
        return []
    cx = x + w / 2.0
    rx = w / 2.0
    ry = max(2.0, min(h * 0.18, w * 0.16))
    top_cy = y + ry
    bot_cy = y + h - ry
    paths: list[list[Point]] = []
    # Top oval cap
    paths.extend(sketchy_ellipse_paths(cx, top_cy, rx, ry, seed, roughness=roughness))
    # Left and right vertical edges
    paths.extend(
        _overshoot_line_paths(x, top_cy, x, bot_cy, seed + 131, roughness=roughness, overshoot=False)
    )
    paths.extend(
        _overshoot_line_paths(x + w, top_cy, x + w, bot_cy, seed + 263, roughness=roughness, overshoot=False)
    )
    # Bottom visible half-arc (angle 0 -> pi)
    rng = random.Random(seed + 397)
    segs = max(16, min(32, int((rx + ry) * 0.4)))
    amp = min(3.0, max(0.5, min(rx, ry) * 0.06)) * roughness
    phase = rng.uniform(0.0, 2.0 * math.pi)
    arc_pts: list[Point] = []
    for i in range(segs + 1):
        t = i / segs
        angle = t * math.pi
        wobble = math.sin(t * math.pi) * amp * math.sin(angle * 3.0 + phase)
        arc_pts.append((cx + rx * math.cos(angle), bot_cy + ry * math.sin(angle) + wobble))
    paths.append(arc_pts)
    return paths


def sketchy_ellipse_paths(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    seed: int,
    roughness: float = 1.4,
) -> list[list[Point]]:
    """Return two smooth, organically wobbly closed strokes for a hand-drawn ellipse."""
    if rx <= 0.0 or ry <= 0.0:
        return []
    rng = random.Random(seed)
    segments = max(28, min(56, int((rx + ry) * 0.55)))
    amp = min(4.2, max(0.6, min(rx, ry) * 0.045)) * roughness
    paths: list[list[Point]] = []
    phase = rng.uniform(0.0, 2.0 * math.pi)
    wobble_p2 = rng.uniform(0.0, 2.0 * math.pi)
    wobble_p3 = rng.uniform(0.0, 2.0 * math.pi)
    wobble_a2 = rng.uniform(0.25, 0.75) * amp
    wobble_a3 = rng.uniform(0.10, 0.40) * amp
    rx_var = rx + rng.uniform(-amp * 0.45, amp * 0.45)
    ry_var = ry + rng.uniform(-amp * 0.45, amp * 0.45)
    ox = rng.uniform(-amp * 0.25, amp * 0.25)
    oy = rng.uniform(-amp * 0.25, amp * 0.25)
    overshoot_steps = 3
    spiral_drift = rng.uniform(-amp * 0.4, amp * 0.4)
    pts: list[Point] = []
    for i in range(segments + overshoot_steps + 1):
        t = i / segments
        angle = phase + t * 2.0 * math.pi
        # Smooth low-frequency wobble (no per-vertex jagged noise)
        r_mod = (
            wobble_a2 * math.sin(2.0 * angle + wobble_p2)
            + wobble_a3 * math.sin(3.0 * angle + wobble_p3)
            + spiral_drift * (t - 0.5)
        )
        pts.append((
            cx + ox + math.cos(angle) * (rx_var + r_mod),
            cy + oy + math.sin(angle) * (ry_var + r_mod),
        ))
    paths.append(pts)
    return paths
