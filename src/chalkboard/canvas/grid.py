# SPDX-License-Identifier: GPL-3.0-or-later
"""Adaptive background grid renderer using Cairo."""

import math

from ..core.camera import Camera
from ..core.math import compute_grid_step


def draw_grid(
    cr,
    camera: Camera,
    width: float,
    height: float,
    dark: bool = False,
    *,
    background_style: str = 'grid',
    show_origin_axes: bool = True,
) -> None:
    """Render background fill, optional grid/dots, and optional origin axes."""
    if width <= 0 or height <= 0:
        return

    # Background fill
    if dark:
        cr.set_source_rgb(0.118, 0.118, 0.125)
    else:
        cr.set_source_rgb(0.980, 0.980, 0.984)
    cr.rectangle(0, 0, width, height)
    cr.fill()

    minor_step, major_step = compute_grid_step(camera.zoom)
    left, top, right, bottom = camera.visible_world_rect(width, height)

    if background_style == 'grid':
        # Minor grid lines
        minor_color = (1.0, 1.0, 1.0, 0.045) if dark else (0.0, 0.0, 0.0, 0.05)
        _draw_lines(cr, camera, left, top, right, bottom, width, height, minor_step, minor_color)

        # Major grid lines
        major_color = (1.0, 1.0, 1.0, 0.095) if dark else (0.0, 0.0, 0.0, 0.105)
        _draw_lines(cr, camera, left, top, right, bottom, width, height, major_step, major_color)
    elif background_style == 'dots':
        dot_color = (1.0, 1.0, 1.0, 0.16) if dark else (0.0, 0.0, 0.0, 0.18)
        _draw_dots(cr, camera, left, top, right, bottom, minor_step, dot_color)

    if not show_origin_axes:
        return

    # Subtle world origin axes (x = 0, y = 0) in neutral grey
    origin_x, origin_y = camera.world_to_screen(0.0, 0.0)
    cr.set_line_width(1.0)
    if dark:
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.22)
    else:
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.22)

    if 0.0 <= origin_x <= width:
        sx = math.floor(origin_x) + 0.5
        cr.move_to(sx, 0.0)
        cr.line_to(sx, height)
        cr.stroke()

    if 0.0 <= origin_y <= height:
        sy = math.floor(origin_y) + 0.5
        cr.move_to(0.0, sy)
        cr.line_to(width, sy)
        cr.stroke()


def _draw_dots(
    cr,
    camera: Camera,
    left: float,
    top: float,
    right: float,
    bottom: float,
    step: float,
    rgba: tuple[float, float, float, float],
) -> None:
    if step <= 0:
        return
    radius = 1.25
    cr.set_source_rgba(*rgba)
    start_x = math.floor(left / step) * step
    start_y = math.floor(top / step) * step
    y = start_y
    while y <= bottom:
        x = start_x
        while x <= right:
            sx, sy = camera.world_to_screen(x, y)
            cr.new_sub_path()
            cr.arc(sx, sy, radius, 0.0, 2.0 * math.pi)
            x += step
        y += step
    cr.fill()


def _draw_lines(
    cr,
    camera: Camera,
    left: float,
    top: float,
    right: float,
    bottom: float,
    width: float,
    height: float,
    step: float,
    rgba: tuple[float, float, float, float],
) -> None:
    if step <= 0:
        return

    cr.set_line_width(1.0)
    cr.set_source_rgba(*rgba)

    start_x = math.floor(left / step) * step
    start_y = math.floor(top / step) * step

    x = start_x
    while x <= right:
        sx, _ = camera.world_to_screen(x, 0.0)
        snapped = math.floor(sx) + 0.5
        cr.move_to(snapped, 0.0)
        cr.line_to(snapped, height)
        x += step

    y = start_y
    while y <= bottom:
        _, sy = camera.world_to_screen(0.0, y)
        snapped = math.floor(sy) + 0.5
        cr.move_to(0.0, snapped)
        cr.line_to(width, snapped)
        y += step

    cr.stroke()
