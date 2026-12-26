# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent command pattern undo/redo history system."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from .document import Document
from .shape import Shape
from .style import Style


@dataclass(frozen=True)
class ShapeTransform:
    """Snapshot of a shape's geometric transform."""

    x: float
    y: float
    width: float
    height: float
    rotation: float

    @classmethod
    def from_shape(cls, shape: Shape) -> 'ShapeTransform':
        return cls(
            x=shape.x,
            y=shape.y,
            width=shape.width,
            height=shape.height,
            rotation=shape.rotation,
        )

    def apply_to(self, shape: Shape) -> None:
        shape.x = self.x
        shape.y = self.y
        shape.width = self.width
        shape.height = self.height
        shape.rotation = self.rotation


class Command(ABC):
    """Base class for reversible document editing commands."""

    @abstractmethod
    def do(self, document: Document) -> None:
        """Apply the command to ``document``."""

    @abstractmethod
    def undo(self, document: Document) -> None:
        """Revert the command on ``document``."""

    def coalesce(self, _other: 'Command') -> bool:
        """Attempt to merge a subsequent command into this one.

        Returns ``True`` if merged, ``False`` otherwise.
        """
        return False


class AddShapesCommand(Command):
    """Adds one or more shapes to the document."""

    def __init__(self, shapes: list[Shape]):
        self._shapes = list(shapes)

    def do(self, document: Document) -> None:
        for shape in self._shapes:
            if document.get_shape(shape.id) is None:
                document.add_shape(shape)

    def undo(self, document: Document) -> None:
        for shape in reversed(self._shapes):
            document.remove_shape(shape.id)


class DeleteShapesCommand(Command):
    """Removes one or more shapes while preserving their z-order on undo."""

    def __init__(self, document: Document, shape_ids: list[str]):
        entries: list[tuple[int, Shape]] = []
        for idx, shape in enumerate(document.shapes):
            if shape.id in shape_ids:
                entries.append((idx, shape))
        self._entries = entries

    def do(self, document: Document) -> None:
        for _idx, shape in self._entries:
            document.remove_shape(shape.id)

    def undo(self, document: Document) -> None:
        for idx, shape in self._entries:
            if document.get_shape(shape.id) is None:
                document.insert_shape(idx, shape)


class TransformShapesCommand(Command):
    """Moves, resizes, or rotates one or more shapes."""

    def __init__(
        self,
        before: dict[str, ShapeTransform],
        after: dict[str, ShapeTransform],
        *,
        coalesce_key: str | None = None,
    ):
        self._before = dict(before)
        self._after = dict(after)
        self.coalesce_key = coalesce_key

    def do(self, document: Document) -> None:
        for shape_id, transform in self._after.items():
            shape = document.get_shape(shape_id)
            if shape is not None:
                transform.apply_to(shape)

    def undo(self, document: Document) -> None:
        for shape_id, transform in self._before.items():
            shape = document.get_shape(shape_id)
            if shape is not None:
                transform.apply_to(shape)

    def coalesce(self, other: Command) -> bool:
        if not isinstance(other, TransformShapesCommand):
            return False
        if self.coalesce_key is None or self.coalesce_key != other.coalesce_key:
            return False
        if set(self._before.keys()) != set(other._before.keys()):
            return False
        self._after = dict(other._after)
        return True


class StyleChangeCommand(Command):
    """Updates styling on one or more shapes."""

    def __init__(
        self,
        before: dict[str, Style],
        after: dict[str, Style],
        *,
        coalesce_key: str | None = None,
    ):
        self._before = {sid: style.copy() for sid, style in before.items()}
        self._after = {sid: style.copy() for sid, style in after.items()}
        self.coalesce_key = coalesce_key

    def do(self, document: Document) -> None:
        for shape_id, style in self._after.items():
            shape = document.get_shape(shape_id)
            if shape is not None:
                shape.style = style.copy()

    def undo(self, document: Document) -> None:
        for shape_id, style in self._before.items():
            shape = document.get_shape(shape_id)
            if shape is not None:
                shape.style = style.copy()

    def coalesce(self, other: Command) -> bool:
        if not isinstance(other, StyleChangeCommand):
            return False
        if self.coalesce_key is None or self.coalesce_key != other.coalesce_key:
            return False
        if set(self._before.keys()) != set(other._before.keys()):
            return False
        self._after = {sid: style.copy() for sid, style in other._after.items()}
        return True


class UpdateTextCommand(Command):
    """Updates the text content and measured bounds of a text shape."""

    def __init__(
        self,
        shape_id: str,
        before: tuple[str, float, float],
        after: tuple[str, float, float],
    ):
        self._shape_id = shape_id
        self._before = before
        self._after = after

    def do(self, document: Document) -> None:
        shape = document.get_shape(self._shape_id)
        if shape is not None:
            shape.text, shape.width, shape.height = self._after

    def undo(self, document: Document) -> None:
        shape = document.get_shape(self._shape_id)
        if shape is not None:
            shape.text, shape.width, shape.height = self._before


class ReorderShapesCommand(Command):
    """Changes z-ordering of shapes in the document."""

    def __init__(self, before_order: list[str], after_order: list[str]):
        self._before_order = list(before_order)
        self._after_order = list(after_order)

    def do(self, document: Document) -> None:
        document.reorder_by_ids(self._after_order)

    def undo(self, document: Document) -> None:
        document.reorder_by_ids(self._before_order)


class History:
    """Bounded undo/redo command stack."""

    def __init__(self, max_depth: int = 100):
        if max_depth < 1:
            raise ValueError('max_depth must be at least 1')
        self._max_depth = max_depth
        self._undo_stack: list[Command] = []
        self._redo_stack: list[Command] = []

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def execute(self, command: Command, document: Document) -> None:
        """Execute ``command`` on ``document`` and push it onto the undo stack."""
        command.do(document)
        self.record(command)

    def record(self, command: Command) -> None:
        """Record an already-applied command, coalescing with the top if possible."""
        self._redo_stack.clear()
        if self._undo_stack and self._undo_stack[-1].coalesce(command):
            return
        self._undo_stack.append(command)
        if len(self._undo_stack) > self._max_depth:
            self._undo_stack.pop(0)

    def undo(self, document: Document) -> bool:
        """Undo the most recent command; returns False if stack is empty."""
        if not self._undo_stack:
            return False
        command = self._undo_stack.pop()
        command.undo(document)
        self._redo_stack.append(command)
        return True

    def redo(self, document: Document) -> bool:
        """Redo the most recently undone command; returns False if stack is empty."""
        if not self._redo_stack:
            return False
        command = self._redo_stack.pop()
        command.do(document)
        self._undo_stack.append(command)
        return True

    def clear(self) -> None:
        self._undo_stack.clear()
        self._redo_stack.clear()
