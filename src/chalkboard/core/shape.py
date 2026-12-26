# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent shape models."""

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4

from .freehand import points_bounds
from .style import Style

Point = tuple[float, float]


class ShapeType(StrEnum):
    """Supported shape types."""

    RECTANGLE = 'rectangle'
    ELLIPSE = 'ellipse'
    DIAMOND = 'diamond'
    LINE = 'line'
    ARROW = 'arrow'
    FREEHAND = 'freehand'
    TEXT = 'text'


@dataclass
class Shape:
    """Base geometric shape stored in world coordinates.

    - Box shapes (rectangle, ellipse, diamond, text): ``(x, y)`` is the origin
      corner and ``(width, height)`` are the signed extents.
    - Line / arrow: ``(x, y)`` is the start point and ``(x + width, y + height)``
      is the end point.
    - Freehand: ``points`` are stored relative to ``(x, y)`` so moving and
      cloning work uniformly.
    """

    id: str
    type: ShapeType
    x: float
    y: float
    width: float = 0.0
    height: float = 0.0
    style: Style = field(default_factory=Style)
    rotation: float = 0.0
    points: list[Point] = field(default_factory=list)
    text: str = ''
    font_size: float = 18.0
    start_arrow: str = 'none'
    end_arrow: str = 'none'
    start_binding: str | None = None
    end_binding: str | None = None

    def normalized_bounds(self) -> tuple[float, float, float, float]:
        """Return axis-aligned ``(min_x, min_y, max_x, max_y)``."""
        if self.type == ShapeType.FREEHAND and self.points:
            px1, py1, px2, py2 = points_bounds(self.points)
            return (self.x + px1, self.y + py1, self.x + px2, self.y + py2)
        x2 = self.x + self.width
        y2 = self.y + self.height
        return (
            min(self.x, x2),
            min(self.y, y2),
            max(self.x, x2),
            max(self.y, y2),
        )

    def bounding_box(self) -> tuple[float, float, float, float]:
        """Return bounds expanded by half the stroke width (and arrowhead room)."""
        min_x, min_y, max_x, max_y = self.normalized_bounds()
        pad = self.style.stroke_width / 2.0
        if self.type == ShapeType.ARROW or self.start_arrow != 'none' or self.end_arrow != 'none':
            pad += max(10.0, self.style.stroke_width * 4.0)
        return (min_x - pad, min_y - pad, max_x + pad, max_y + pad)

    def is_degenerate(self, min_size: float = 2.0) -> bool:
        """Return True when the shape is too small or empty to keep."""
        if self.type == ShapeType.FREEHAND:
            return len(self.points) < 2
        if self.type == ShapeType.TEXT:
            return not self.text.strip()
        if self.type in (ShapeType.LINE, ShapeType.ARROW):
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

    def world_points(self) -> list[Point]:
        """Return freehand stroke points in world coordinates."""
        return [(self.x + px, self.y + py) for px, py in self.points]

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
            points=list(self.points),
            text=self.text,
            font_size=self.font_size,
            start_arrow=self.start_arrow,
            end_arrow=self.end_arrow,
            start_binding=self.start_binding if not new_id else None,
            end_binding=self.end_binding if not new_id else None,
        )


def new_shape(
    shape_type: ShapeType | str,
    x: float,
    y: float,
    width: float = 0.0,
    height: float = 0.0,
    style: Style | None = None,
    shape_id: str | None = None,
    **kwargs,
) -> Shape:
    """Create a new ``Shape`` with a unique ID and independent style copy."""
    stype = ShapeType(shape_type)
    if stype == ShapeType.ARROW:
        kwargs.setdefault('end_arrow', 'arrow')
    return Shape(
        id=shape_id if shape_id is not None else f'shape-{uuid4().hex[:12]}',
        type=stype,
        x=float(x),
        y=float(y),
        width=float(width),
        height=float(height),
        style=style.copy() if style is not None else Style(),
        **kwargs,
    )
