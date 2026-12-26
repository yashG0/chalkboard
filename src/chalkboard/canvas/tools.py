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
    LINE = 'line'
    ARROW = 'arrow'
    FREEHAND = 'freehand'
    TEXT = 'text'
    ERASER = 'eraser'

    @property
    def is_shape_tool(self) -> bool:
        return self in (
            Tool.RECTANGLE,
            Tool.ELLIPSE,
            Tool.DIAMOND,
            Tool.LINE,
            Tool.ARROW,
            Tool.FREEHAND,
        )

    def to_shape_type(self) -> ShapeType:
        if self in (Tool.SELECT, Tool.ERASER):
            raise ValueError(f'{self!r} is not a shape creation tool')
        return ShapeType(self.value)
