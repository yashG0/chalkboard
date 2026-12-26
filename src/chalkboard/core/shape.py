# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent shape models."""

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4

from .style import Style


class ShapeType(StrEnum):
    """Supported shape types."""

    RECTANGLE = 'rectangle'
    ELLIPSE = 'ellipse'
    DIAMOND = 'diamond'
    LINE = 'line'


@dataclass
class Shape:
    """Base geometric shape stored in world coordinates.

    For box shapes (rectangle, ellipse, diamond), ``(x, y)`` is the drag start
    corner and ``(width, height)`` are the signed extents. For ``line``,
    ``(x, y)`` is the start point and ``(x + width, y + height)`` is the end
    point.
    """

    id: str
    type: ShapeType
    x: float
    y: float
    width: float = 0.0
    height: float = 0.0
    style: Style = field(default_factory=Style)
    rotation: float = 0.0

    def normalized_bounds(self) -> tuple[float, float, float, float]:
        """Return axis-aligned ``(min_x, min_y, max_x, max_y)``."""
        x2 = self.x + self.width
        y2 = self.y + self.height
        return (
            min(self.x, x2),
            min(self.y, y2),
            max(self.x, x2),
            max(self.y, y2),
        )

    def bounding_box(self) -> tuple[float, float, float, float]:
        """Return bounds expanded by half the stroke width."""
        min_x, min_y, max_x, max_y = self.normalized_bounds()
        pad = self.style.stroke_width / 2.0
        return (min_x - pad, min_y - pad, max_x + pad, max_y + pad)

    def is_degenerate(self, min_size: float = 2.0) -> bool:
        """Return True when the shape is too small to be meaningful."""
        if self.type == ShapeType.LINE:
            return (self.width * self.width + self.height * self.height) < (min_size * min_size)
        return abs(self.width) < min_size and abs(self.height) < min_size

    def intersects_rect(self, rect: tuple[float, float, float, float]) -> bool:
        """Return True if this shape's bounding box overlaps ``rect``."""
        ax1, ay1, ax2, ay2 = self.bounding_box()
        bx1, by1, bx2, by2 = rect
        return not (ax2 < bx1 or ax1 > bx2 or ay2 < by1 or ay1 > by2)

    def move(self, dx: float, dy: float) -> None:
        """Translate this shape by world delta ``(dx, dy)``."""
        self.x += dx
        self.y += dy

    def clone(
        self,
        *,
        dx: float = 0.0,
        dy: float = 0.0,
        new_id: bool = True,
    ) -> 'Shape':
        """Return an independent copy of this shape, optionally offset."""
        return Shape(
            id=f'shape-{uuid4().hex[:12]}' if new_id else self.id,
            type=self.type,
            x=self.x + dx,
            y=self.y + dy,
            width=self.width,
            height=self.height,
            style=self.style.copy(),
            rotation=self.rotation,
        )


def new_shape(
    shape_type: ShapeType | str,
    x: float,
    y: float,
    width: float = 0.0,
    height: float = 0.0,
    style: Style | None = None,
    shape_id: str | None = None,
) -> Shape:
    """Create a new ``Shape`` with a unique ID and independent style copy."""
    return Shape(
        id=shape_id if shape_id is not None else f'shape-{uuid4().hex[:12]}',
        type=ShapeType(shape_type),
        x=float(x),
        y=float(y),
        width=float(width),
        height=float(height),
        style=style.copy() if style is not None else Style(),
    )
