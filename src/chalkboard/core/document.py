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

    def order_bring_to_front(self, shape_ids: set[str]) -> list[str]:
        rest = [s.id for s in self.shapes if s.id not in shape_ids]
        moving = [s.id for s in self.shapes if s.id in shape_ids]
        return rest + moving

    def order_send_to_back(self, shape_ids: set[str]) -> list[str]:
        moving = [s.id for s in self.shapes if s.id in shape_ids]
        rest = [s.id for s in self.shapes if s.id not in shape_ids]
        return moving + rest

    def order_bring_forward(self, shape_ids: set[str]) -> list[str]:
        order = self.shape_order()
        for idx in range(len(order) - 2, -1, -1):
            if order[idx] in shape_ids and order[idx + 1] not in shape_ids:
                order[idx], order[idx + 1] = order[idx + 1], order[idx]
        return order

    def order_send_backward(self, shape_ids: set[str]) -> list[str]:
        order = self.shape_order()
        for idx in range(1, len(order)):
            if order[idx] in shape_ids and order[idx - 1] not in shape_ids:
                order[idx], order[idx - 1] = order[idx - 1], order[idx]
        return order

    def update_bindings(self, moved_ids: set[str] | None = None) -> None:
        """Update start/end coordinates of arrows bound to target shapes."""
        from .geometry import shape_center
        from .shape import ShapeType

        for shape in self.shapes:
            if shape.type not in (ShapeType.ARROW, ShapeType.LINE):
                continue
            start_x, start_y = shape.x, shape.y
            end_x, end_y = shape.x + shape.width, shape.y + shape.height
            changed = False

            if shape.start_binding and (moved_ids is None or shape.start_binding in moved_ids):
                target = self.get_shape(shape.start_binding)
                if target is not None:
                    start_x, start_y = shape_center(target)
                    changed = True
                else:
                    shape.start_binding = None

            if shape.end_binding and (moved_ids is None or shape.end_binding in moved_ids):
                target = self.get_shape(shape.end_binding)
                if target is not None:
                    end_x, end_y = shape_center(target)
                    changed = True
                else:
                    shape.end_binding = None

            if changed:
                shape.x = start_x
                shape.y = start_y
                shape.width = end_x - start_x
                shape.height = end_y - start_y
