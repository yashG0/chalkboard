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

    def index_of(self, shape_id: str) -> int:
        """Return the z-order index of ``shape_id``, or ``-1`` if absent."""
        for idx, shape in enumerate(self.shapes):
            if shape.id == shape_id:
                return idx
        return -1

    def insert_shape(self, index: int, shape: Shape) -> None:
        index = max(0, min(index, len(self.shapes)))
        self.shapes.insert(index, shape)

    def shape_order(self) -> list[str]:
        return [shape.id for shape in self.shapes]

    def reorder_by_ids(self, ordered_ids: list[str]) -> None:
        """Reorder ``shapes`` to match ``ordered_ids``, keeping unlisted shapes last."""
        by_id = {shape.id: shape for shape in self.shapes}
        reordered: list[Shape] = []
        seen: set[str] = set()
        for sid in ordered_ids:
            shape = by_id.get(sid)
            if shape is not None and sid not in seen:
                reordered.append(shape)
                seen.add(sid)
        for shape in self.shapes:
            if shape.id not in seen:
                reordered.append(shape)
        self.shapes = reordered
