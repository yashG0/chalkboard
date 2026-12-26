# SPDX-License-Identifier: GPL-3.0-or-later
"""Small GTK-independent math helpers."""


def clamp(value: float, minimum: float, maximum: float) -> float:
    """Clamp ``value`` to the inclusive range ``[minimum, maximum]``."""
    if value < minimum:
        return minimum
    if value > maximum:
        return maximum
    return value


def compute_grid_step(
    zoom: float,
    base_step: float = 20.0,
    min_pixel_spacing: float = 16.0,
    max_pixel_spacing: float = 80.0,
) -> tuple[float, float]:
    """Return ``(minor_step, major_step)`` in world units for ``zoom``.

    Scales ``base_step`` by powers of 2/5/10 so the on-screen spacing stays
    within a comfortable visual band regardless of zoom level.
    """
    if zoom <= 0:
        raise ValueError('zoom must be positive')

    step = base_step
    multipliers = (2.0, 2.5, 2.0)  # cycles cleanly through 1, 2, 5, 10
    idx = 0
    while step * zoom < min_pixel_spacing:
        step *= multipliers[idx % len(multipliers)]
        idx += 1

    idx = len(multipliers) - 1
    while step * zoom > max_pixel_spacing:
        step /= multipliers[idx % len(multipliers)]
        idx -= 1

    return step, step * 5.0
