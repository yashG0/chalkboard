# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent document container for shapes."""

from dataclasses import dataclass, field

from .shape import Shape


@dataclass
class Document:
    """Holds the ordered list of shapes on a board."""

    name: str = 'Untitled Board'
    shapes: list[Shape] = field(default_factory=list)

    def add_shape(self, shape: Shape) -> None:
        self.shapes.append(shape)

    def remove_shape(self, shape_id: str) -> Shape | None:
        for idx, shape in enumerate(self.shapes):
            if shape.id == shape_id:
                return self.shapes.pop(idx)
        return None

    def get_shape(self, shape_id: str) -> Shape | None:
        for shape in self.shapes:
            if shape.id == shape_id:
                return shape
        return None

    def clear(self) -> None:
        self.shapes.clear()
