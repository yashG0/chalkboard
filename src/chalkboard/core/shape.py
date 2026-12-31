# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent shape models."""

from dataclasses import dataclass, field
from enum import StrEnum
import random
from typing import Any
from uuid import uuid4

from .freehand import points_bounds
from .style import (
    DEFAULT_FONT_FAMILY,
    DEFAULT_FONT_SIZE,
    Style,
    normalize_font_family,
    normalize_text_align,
)

Point = tuple[float, float]


def new_id() -> str:
    """Generate a new canonical UUIDv4 string."""
    return str(uuid4())


class ShapeType(StrEnum):
    """Supported shape types."""

    RECTANGLE = 'rectangle'
    ELLIPSE = 'ellipse'
    DIAMOND = 'diamond'
    CYLINDER = 'cylinder'
    TABLE = 'table'
    LINE = 'line'
    ARROW = 'arrow'
    FREEHAND = 'freehand'
    TEXT = 'text'
    FRAME = 'frame'
    NOTE = 'note'
    IMAGE = 'image'


TABLE_HEADER_H = 38.0
TABLE_ROW_H = 28.0
TABLE_DEFAULT_WIDTH = 250.0
TABLE_MIN_WIDTH = 160.0
TABLE_DEFAULT_TITLE = 'table_name'
TABLE_KEY_OPTIONS = ('', 'PK', 'FK', 'UQ')
TABLE_TYPE_PRESETS = ('UUID', 'INT', 'BIGINT', 'TEXT', 'VARCHAR', 'BOOL', 'TIMESTAMPTZ', 'JSONB')


def default_table_columns() -> list[dict[str, str]]:
    """Return fresh starter columns for a new database schema table."""
    return [
        {'name': 'id', 'type': 'UUID', 'key': 'PK'},
    ]


def normalize_table_columns(raw: Any) -> list[dict[str, str]]:
    """Normalize serialized table columns into independent string dicts."""
    if not isinstance(raw, list):
        return []
    cols: list[dict[str, str]] = []
    for item in raw:
        if isinstance(item, dict):
            cols.append({
                'name': str(item.get('name', '')),
                'type': str(item.get('type', '')),
                'key': str(item.get('key', '')),
            })
    return cols


def table_min_height(columns: list[dict[str, str]]) -> float:
    """Return the minimum world height needed to show the header and all rows."""
    return TABLE_HEADER_H + max(1, len(columns)) * TABLE_ROW_H


@dataclass
class Shape:
    """Base geometric shape stored in world coordinates.

    - Box shapes (rectangle, ellipse, diamond, cylinder, text): ``(x, y)`` is the origin
      corner and ``(width, height)`` are the signed extents.
    - Line / arrow: ``(x, y)`` is the start point and ``(x + width, y + height)``
      is the end point.
    - Freehand: ``points`` are stored relative to ``(x, y)`` so moving and
      cloning work uniformly.
    - ``z_index`` is a lexicographically sortable fractional-index key.
    """

    id: str
    type: ShapeType
    x: float
    y: float
    width: float = 0.0
    height: float = 0.0
    style: Style = field(default_factory=Style)
    rotation: float = 0.0
    z_index: str = ''
    curve_offset: float = 0.0
    points: list[Point] = field(default_factory=list)
    pressures: list[float] = field(default_factory=list)
    is_highlighter: bool = False
    text: str = ''
    font_size: float = DEFAULT_FONT_SIZE
    font_family: str = DEFAULT_FONT_FAMILY
    text_align: str | None = None
    start_arrow: str = 'none'
    end_arrow: str = 'none'
    start_binding: str | None = None
    end_binding: str | None = None
    start_anchor: tuple[float, float] | None = None
    end_anchor: tuple[float, float] | None = None
    group_id: str | None = None
    locked: bool = False
    asset_id: str | None = None
    table_title: str = ''
    table_columns: list[dict[str, str]] = field(default_factory=list)
    seed: int = field(default_factory=lambda: random.randint(1, 2**31 - 1))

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
        """Return bounds expanded by half the stroke width (and arrowhead/curve room)."""
        min_x, min_y, max_x, max_y = self.normalized_bounds()
        if self.type in (ShapeType.LINE, ShapeType.ARROW) and self.curve_offset != 0.0:
            from .geometry import arrow_control_point

            x1, y1 = self.x, self.y
            x2, y2 = self.x + self.width, self.y + self.height
            cx, cy = arrow_control_point(x1, y1, x2, y2, self.curve_offset)
            min_x = min(min_x, cx)
            min_y = min(min_y, cy)
            max_x = max(max_x, cx)
            max_y = max(max_y, cy)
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
            id=globals()['new_id']() if new_id else self.id,
            type=self.type,
            x=self.x + dx,
            y=self.y + dy,
            width=self.width,
            height=self.height,
            style=self.style.copy(),
            rotation=self.rotation,
            z_index='' if new_id else self.z_index,
            curve_offset=self.curve_offset,
            points=[(p[0], p[1]) for p in self.points],
            pressures=list(self.pressures),
            is_highlighter=self.is_highlighter,
            text=self.text,
            font_size=self.font_size,
            font_family=self.font_family,
            text_align=self.text_align,
            start_arrow=self.start_arrow,
            end_arrow=self.end_arrow,
            start_binding=self.start_binding if not new_id else None,
            end_binding=self.end_binding if not new_id else None,
            start_anchor=(
                (self.start_anchor[0], self.start_anchor[1])
                if (not new_id and self.start_anchor is not None)
                else None
            ),
            end_anchor=(
                (self.end_anchor[0], self.end_anchor[1])
                if (not new_id and self.end_anchor is not None)
                else None
            ),
            group_id=None if new_id else self.group_id,
            locked=False if new_id else self.locked,
            asset_id=self.asset_id,
            table_title=self.table_title,
            table_columns=[dict(col) for col in self.table_columns],
            seed=random.randint(1, 2**31 - 1) if new_id else self.seed,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize this shape to a JSON-safe dictionary."""
        data: dict[str, Any] = {
            'id': self.id,
            'type': self.type.value,
            'x': self.x,
            'y': self.y,
            'width': self.width,
            'height': self.height,
            'rotation': self.rotation,
            'z_index': self.z_index,
            'style': self.style.to_dict(),
        }
        if self.type == ShapeType.FREEHAND or self.points:
            data['points'] = [[px, py] for px, py in self.points]
        if self.pressures:
            data['pressures'] = [round(p, 3) for p in self.pressures]
        if self.is_highlighter:
            data['is_highlighter'] = True
        if self.curve_offset != 0.0:
            data['curve_offset'] = self.curve_offset
        if self.type == ShapeType.TEXT or self.text:
            data['text'] = self.text
            data['font_size'] = self.font_size
            if self.text_align is not None:
                data['text_align'] = self.text_align
        if self.font_family != DEFAULT_FONT_FAMILY:
            data['font_family'] = self.font_family
        if self.start_arrow != 'none':
            data['start_arrow'] = self.start_arrow
        if self.end_arrow != 'none':
            data['end_arrow'] = self.end_arrow
        if self.start_binding is not None:
            data['start_binding'] = self.start_binding
        if self.end_binding is not None:
            data['end_binding'] = self.end_binding
        if self.start_anchor is not None:
            data['start_anchor'] = [round(self.start_anchor[0], 4), round(self.start_anchor[1], 4)]
        if self.end_anchor is not None:
            data['end_anchor'] = [round(self.end_anchor[0], 4), round(self.end_anchor[1], 4)]
        if self.group_id is not None:
            data['group_id'] = self.group_id
        if self.locked:
            data['locked'] = True
        if self.asset_id is not None:
            data['asset_id'] = self.asset_id
        if self.type == ShapeType.TABLE or self.table_title or self.table_columns:
            data['table_title'] = self.table_title
            data['table_columns'] = [dict(col) for col in self.table_columns]
        data['seed'] = self.seed
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> 'Shape':
        """Deserialize a shape dictionary into a ``Shape`` instance."""
        shape_type = ShapeType(raw['type'])
        style_raw = raw.get('style')
        style = Style.from_dict(style_raw) if isinstance(style_raw, dict) else Style()
        points_raw = raw.get('points', [])
        points = [(float(p[0]), float(p[1])) for p in points_raw]
        pressures_raw = raw.get('pressures', [])
        pressures = [float(p) for p in pressures_raw]
        default_end_arrow = 'arrow' if shape_type == ShapeType.ARROW else 'none'
        return cls(
            id=str(raw['id']),
            type=shape_type,
            x=float(raw['x']),
            y=float(raw['y']),
            width=float(raw.get('width', 0.0)),
            height=float(raw.get('height', 0.0)),
            rotation=float(raw.get('rotation', 0.0)),
            z_index=str(raw.get('z_index', '')),
            curve_offset=float(raw.get('curve_offset', 0.0)),
            style=style,
            points=points,
            pressures=pressures,
            is_highlighter=bool(raw.get('is_highlighter', False)),
            text=str(raw.get('text', '')),
            font_size=float(raw.get('font_size', DEFAULT_FONT_SIZE)),
            font_family=normalize_font_family(raw.get('font_family')),
            text_align=normalize_text_align(raw.get('text_align')),
            start_arrow=str(raw.get('start_arrow', 'none')),
            end_arrow=str(raw.get('end_arrow', default_end_arrow)),
            start_binding=raw.get('start_binding'),
            end_binding=raw.get('end_binding'),
            start_anchor=_parse_anchor(raw.get('start_anchor')),
            end_anchor=_parse_anchor(raw.get('end_anchor')),
            group_id=raw.get('group_id'),
            locked=bool(raw.get('locked', False)),
            asset_id=raw.get('asset_id'),
            table_title=str(raw.get('table_title', '')),
            table_columns=normalize_table_columns(raw.get('table_columns')),
            seed=int(raw['seed']) if 'seed' in raw else random.randint(1, 2**31 - 1),
        )


def _parse_anchor(raw: Any) -> tuple[float, float] | None:
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        try:
            ax = max(0.0, min(1.0, float(raw[0])))
            ay = max(0.0, min(1.0, float(raw[1])))
            return (ax, ay)
        except (TypeError, ValueError):
            return None
    return None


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
    """Create a new ``Shape`` with a UUIDv4 ID and independent style copy."""
    stype = ShapeType(shape_type)
    if stype == ShapeType.ARROW:
        kwargs.setdefault('end_arrow', 'arrow')
    return Shape(
        id=shape_id if shape_id is not None else new_id(),
        type=stype,
        x=float(x),
        y=float(y),
        width=float(width),
        height=float(height),
        style=style.copy() if style is not None else Style(),
        **kwargs,
    )
