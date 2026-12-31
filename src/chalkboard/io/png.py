# SPDX-License-Identifier: GPL-3.0-or-later
"""PNG raster exporter using Cairo."""

import io
import math
from pathlib import Path

import cairo

from ..canvas.renderer import draw_shape
from ..core.document import Document
from ..core.style import CANVAS_BG_DARK_RGB, CANVAS_BG_LIGHT_RGB
from .json import DEFAULT_CORNER_RADIUS, atomic_write_bytes
from .svg import DEFAULT_EXPORT_PADDING, compute_export_bounds


def export_png_surface(
    document: Document,
    *,
    scale: int = 1,
    transparent: bool = False,
    dark: bool = False,
    padding: float = DEFAULT_EXPORT_PADDING,
    assets: dict[str, bytes] | None = None,
    corner_radius: float = DEFAULT_CORNER_RADIUS,
) -> cairo.ImageSurface:
    """Render ``document`` onto a Cairo ARGB32 image surface at ``scale``."""
    if scale < 1:
        raise ValueError('scale must be at least 1')

    min_x, min_y, max_x, max_y = compute_export_bounds(document.shapes, padding=padding)
    world_w = max(1.0, max_x - min_x)
    world_h = max(1.0, max_y - min_y)
    px_w = max(1, int(math.ceil(world_w * scale)))
    px_h = max(1, int(math.ceil(world_h * scale)))

    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, px_w, px_h)
    cr = cairo.Context(surface)

    if not transparent:
        cr.set_source_rgb(*(CANVAS_BG_DARK_RGB if dark else CANVAS_BG_LIGHT_RGB))
        cr.paint()

    cr.scale(float(scale), float(scale))
    cr.translate(-min_x, -min_y)

    for shape in document.shapes:
        draw_shape(cr, shape, dark=dark, assets=assets, corner_radius=corner_radius)

    surface.flush()
    return surface


def export_png_bytes(
    document: Document,
    *,
    scale: int = 1,
    transparent: bool = False,
    dark: bool = False,
    padding: float = DEFAULT_EXPORT_PADDING,
    assets: dict[str, bytes] | None = None,
    corner_radius: float = DEFAULT_CORNER_RADIUS,
) -> bytes:
    """Render ``document`` to PNG bytes."""
    surface = export_png_surface(
        document,
        scale=scale,
        transparent=transparent,
        dark=dark,
        padding=padding,
        assets=assets,
        corner_radius=corner_radius,
    )
    buf = io.BytesIO()
    surface.write_to_png(buf)
    return buf.getvalue()


def export_png(
    path: str | Path,
    document: Document,
    *,
    scale: int = 1,
    transparent: bool = False,
    dark: bool = False,
    padding: float = DEFAULT_EXPORT_PADDING,
    assets: dict[str, bytes] | None = None,
    corner_radius: float = DEFAULT_CORNER_RADIUS,
) -> None:
    """Write ``document`` to ``path`` as a PNG image."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    png = export_png_bytes(
        document,
        scale=scale,
        transparent=transparent,
        dark=dark,
        padding=padding,
        assets=assets,
        corner_radius=corner_radius,
    )
    atomic_write_bytes(target, png, prefix='.export-')
