# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent deterministic hand-drawn (sketchy) path generator."""

import math
import random

Point = tuple[float, float]


def sketchy_line_paths(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    seed: int,
    roughness: float = 1.4,
) -> list[list[Point]]:
    """Return two subtly offset bowed polylines for a hand-drawn line."""
    rng = random.Random(seed)
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    if length < 1.0:
        return [[(x1, y1), (x2, y2)]]

    nx = -dy / length
    ny = dx / length
    amp = min(4.0, max(0.6, length * 0.015)) * roughness
    paths: list[list[Point]] = []

    for pass_idx in range(2):
        jitter = amp * (1.0 if pass_idx == 0 else 0.75)
        steps = max(2, min(8, int(length / 45.0) + 2))
        bow = rng.uniform(-jitter, jitter)
        pts: list[Point] = []
        for i in range(steps + 1):
            t = i / steps
            px = x1 + dx * t
            py = y1 + dy * t
            if i == 0 or i == steps:
                off = rng.uniform(-jitter * 0.35, jitter * 0.35)
            else:
                envelope = math.sin(t * math.pi)
                off = bow * envelope + rng.uniform(-jitter * 0.45, jitter * 0.45)
            pts.append((px + nx * off, py + ny * off))
        paths.append(pts)
    return paths


def sketchy_rect_paths(
    x: float,
    y: float,
    w: float,
    h: float,
    seed: int,
    roughness: float = 1.4,
) -> list[list[Point]]:
    """Return sketchy polylines for the 4 edges of a rectangle."""
    edges = (
        (x, y, x + w, y),
        (x + w, y, x + w, y + h),
        (x + w, y + h, x, y + h),
        (x, y + h, x, y),
    )
    paths: list[list[Point]] = []
    for idx, (x1, y1, x2, y2) in enumerate(edges):
        paths.extend(sketchy_line_paths(x1, y1, x2, y2, seed + idx * 97, roughness=roughness))
    return paths


def sketchy_diamond_paths(
    x: float,
    y: float,
    w: float,
    h: float,
    seed: int,
    roughness: float = 1.4,
) -> list[list[Point]]:
    """Return sketchy polylines for the 4 edges of a diamond."""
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
        paths.extend(sketchy_line_paths(x1, y1, x2, y2, seed + idx * 131, roughness=roughness))
    return paths


def sketchy_ellipse_paths(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    seed: int,
    roughness: float = 1.4,
) -> list[list[Point]]:
    """Return two subtly wobbly closed polylines for a hand-drawn ellipse."""
    if rx <= 0.0 or ry <= 0.0:
        return []
    rng = random.Random(seed)
    segments = max(20, min(48, int((rx + ry) * 0.45)))
    amp = min(3.5, max(0.5, min(rx, ry) * 0.04)) * roughness
    paths: list[list[Point]] = []

    for pass_idx in range(2):
        phase = rng.uniform(0.0, 2.0 * math.pi)
        rx_var = rx + rng.uniform(-amp * 0.6, amp * 0.6)
        ry_var = ry + rng.uniform(-amp * 0.6, amp * 0.6)
        pts: list[Point] = []
        for i in range(segments + 2):  # slight overshoot feels hand-drawn
            angle = phase + (i / segments) * 2.0 * math.pi
            jitter = rng.uniform(-amp * 0.35, amp * 0.35) * (1.0 if pass_idx == 0 else 0.7)
            pts.append((
                cx + math.cos(angle) * (rx_var + jitter),
                cy + math.sin(angle) * (ry_var + jitter),
            ))
        paths.append(pts)
    return paths
