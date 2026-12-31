# SPDX-License-Identifier: GPL-3.0-or-later
"""Drawing and selection tool definitions."""

from enum import StrEnum

from ..core.shape import ShapeType


class Tool(StrEnum):
    """Active pointer interaction tool on the canvas."""

    SELECT = 'select'
    RECTANGLE = 'rectangle'
    ELLIPSE = 'ellipse'
    DIAMOND = 'diamond'
    CYLINDER = 'cylinder'
    TABLE = 'table'
    LINE = 'line'
    ARROW = 'arrow'
    FREEHAND = 'freehand'
    HIGHLIGHTER = 'highlighter'
    TEXT = 'text'
    FRAME = 'frame'
    NOTE = 'note'
    ERASER = 'eraser'

    @property
    def is_shape_tool(self) -> bool:
        return self in (
            Tool.RECTANGLE,
            Tool.ELLIPSE,
            Tool.DIAMOND,
            Tool.CYLINDER,
            Tool.TABLE,
            Tool.LINE,
            Tool.ARROW,
            Tool.FREEHAND,
            Tool.HIGHLIGHTER,
            Tool.FRAME,
            Tool.NOTE,
        )

    def to_shape_type(self) -> ShapeType:
        if self in (Tool.SELECT, Tool.ERASER):
            raise ValueError(f'{self!r} is not a shape creation tool')
        if self == Tool.HIGHLIGHTER:
            return ShapeType.FREEHAND
        return ShapeType(self.value)
