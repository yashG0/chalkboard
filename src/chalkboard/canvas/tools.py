# SPDX-License-Identifier: GPL-3.0-or-later
"""Drawing tool definitions."""

from enum import StrEnum

from ..core.shape import ShapeType


class Tool(StrEnum):
    """Active pointer interaction tool on the canvas."""

    RECTANGLE = 'rectangle'
    ELLIPSE = 'ellipse'
    DIAMOND = 'diamond'
    LINE = 'line'

    def to_shape_type(self) -> ShapeType:
        return ShapeType(self.value)
