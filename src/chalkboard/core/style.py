# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent shape styling and color parsing."""

from dataclasses import dataclass

from .math import clamp

DEFAULT_STROKE = '#222222'
DEFAULT_FILL = 'transparent'
DEFAULT_STROKE_WIDTH = 2.0
DEFAULT_OPACITY = 1.0


def parse_hex_color(color: str | None) -> tuple[float, float, float, float] | None:
    """Parse a hex color string into normalized ``(r, g, b, a)`` floats.

    Returns ``None`` for ``None`` or ``'transparent'``.
    Supports ``#RGB``, ``#RGBA``, ``#RRGGBB``, and ``#RRGGBBAA``.
    """
    if color is None:
        return None
    value = color.strip().lower()
    if not value or value == 'transparent':
        return None
    if not value.startswith('#'):
        raise ValueError(f'unsupported color format: {color!r}')

    hex_part = value[1:]
    if len(hex_part) == 3:
        r, g, b = (int(c * 2, 16) / 255.0 for c in hex_part)
        return (r, g, b, 1.0)
    if len(hex_part) == 4:
        r, g, b, a = (int(c * 2, 16) / 255.0 for c in hex_part)
        return (r, g, b, a)
    if len(hex_part) == 6:
        r = int(hex_part[0:2], 16) / 255.0
        g = int(hex_part[2:4], 16) / 255.0
        b = int(hex_part[4:6], 16) / 255.0
        return (r, g, b, 1.0)
    if len(hex_part) == 8:
        r = int(hex_part[0:2], 16) / 255.0
        g = int(hex_part[2:4], 16) / 255.0
        b = int(hex_part[4:6], 16) / 255.0
        a = int(hex_part[6:8], 16) / 255.0
        return (r, g, b, a)

    raise ValueError(f'invalid hex color length: {color!r}')


@dataclass
class Style:
    """Visual styling attributes for a shape."""

    stroke: str = DEFAULT_STROKE
    fill: str = DEFAULT_FILL
    stroke_width: float = DEFAULT_STROKE_WIDTH
    opacity: float = DEFAULT_OPACITY

    def __post_init__(self) -> None:
        self.stroke_width = max(0.0, float(self.stroke_width))
        self.opacity = clamp(float(self.opacity), 0.0, 1.0)

    def copy(self) -> 'Style':
        """Return a shallow copy of this style."""
        return Style(
            stroke=self.stroke,
            fill=self.fill,
            stroke_width=self.stroke_width,
            opacity=self.opacity,
        )

    def to_dict(self) -> dict:
        return {
            'stroke': self.stroke,
            'fill': self.fill,
            'stroke_width': self.stroke_width,
            'opacity': self.opacity,
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'Style':
        return cls(
            stroke=data.get('stroke', DEFAULT_STROKE),
            fill=data.get('fill', DEFAULT_FILL),
            stroke_width=data.get('stroke_width', DEFAULT_STROKE_WIDTH),
            opacity=data.get('opacity', DEFAULT_OPACITY),
        )
