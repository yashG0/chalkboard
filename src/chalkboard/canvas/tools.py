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

    @property
    def is_shape_tool(self) -> bool:
        return self != Tool.SELECT

    def to_shape_type(self) -> ShapeType:
        if not self.is_shape_tool:
            raise ValueError(f'{self!r} is not a shape creation tool')
        return ShapeType(self.value)
