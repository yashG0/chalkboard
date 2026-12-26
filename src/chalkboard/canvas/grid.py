# SPDX-License-Identifier: GPL-3.0-or-later
"""Adaptive background grid renderer using Cairo."""

import math

from ..core.camera import Camera
from ..core.math import compute_grid_step
from ..core.style import (
    CANVAS_BG_DARK_RGB,
    CANVAS_BG_LIGHT_RGB,
    DEFAULT_PAGE_PRESET,
    page_bounds,
)


def draw_grid(
    cr,
    camera: Camera,
    width: float,
    height: float,
    dark: bool = False,
    *,
    background_style: str = 'grid',
    show_origin_axes: bool = True,
    page_mode: bool = False,
    page_preset: str = DEFAULT_PAGE_PRESET,
) -> None:
    """Render background fill, optional page frame, grid/dots, and origin axes."""
    if width <= 0 or height <= 0:
        return

    # Background fill (slightly recessed outside the sheet when page mode is active)
    if page_mode:
        if dark:
            cr.set_source_rgb(0.086, 0.086, 0.094)
        else:
            cr.set_source_rgb(0.933, 0.933, 0.945)
    elif dark:
        cr.set_source_rgb(*CANVAS_BG_DARK_RGB)
    else:
        cr.set_source_rgb(*CANVAS_BG_LIGHT_RGB)
    cr.rectangle(0, 0, width, height)
    cr.fill()

    if page_mode:
        _draw_page_frame(cr, camera, page_preset, dark=dark)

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


def _draw_page_frame(cr, camera: Camera, preset: str, *, dark: bool) -> None:
    """Render a subtle non-interactive visual sheet boundary behind grid & shapes."""
    min_x, min_y, max_x, max_y = page_bounds(preset)
    sx1, sy1 = camera.world_to_screen(min_x, min_y)
    sx2, sy2 = camera.world_to_screen(max_x, max_y)
    sw = sx2 - sx1
    sh = sy2 - sy1
    if sw <= 2.0 or sh <= 2.0:
        return

    # Ambient sheet shadow
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.36 if dark else 0.10)
    cr.rectangle(sx1 + 2.0, sy1 + 4.0, sw, sh)
    cr.fill()

    # Sheet surface using the standard canvas background tokens
    cr.set_source_rgb(*(CANVAS_BG_DARK_RGB if dark else CANVAS_BG_LIGHT_RGB))
    cr.rectangle(sx1, sy1, sw, sh)
    cr.fill_preserve()

    # Subtle crisp boundary
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.18) if dark else cr.set_source_rgba(0.0, 0.0, 0.0, 0.16)
    cr.set_line_width(1.0)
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
