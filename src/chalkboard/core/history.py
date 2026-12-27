# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent command pattern undo/redo history routed through apply()."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from .changes import CreateShape, DeleteShape, UpdateShape
from .document import Document
from .fractional_index import key_between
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

    def to_fields(self) -> dict[str, float]:
        return {
            'x': self.x,
            'y': self.y,
            'width': self.width,
            'height': self.height,
            'rotation': self.rotation,
        }


class Command(ABC):
    """Base class for reversible document editing commands."""

    @abstractmethod
    def do(self, document: Document) -> None:
        """Apply the command to ``document``."""

    @abstractmethod
    def undo(self, document: Document) -> None:
        """Revert the command on ``document``."""

    def coalesce(self, _other: 'Command') -> bool:
        return False


class AddShapesCommand(Command):
    """Adds one or more shapes to the document."""

    def __init__(self, shapes: list[Shape]):
        self._snapshots = [s.to_dict() for s in shapes]

    def do(self, document: Document) -> None:
        prev_key = max((s.z_index for s in document.shapes), default=None)
        changes = []
        updated_snapshots = []
        for snap in self._snapshots:
            item = dict(snap)
            if not item.get('z_index'):
                item['z_index'] = key_between(prev_key, None)
                prev_key = item['z_index']
            elif prev_key is None or item['z_index'] > prev_key:
                prev_key = item['z_index']
            updated_snapshots.append(item)
            changes.append(CreateShape(shape_id=item['id'], data=item))
        self._snapshots = updated_snapshots
        document.apply(changes)
        affected: set[str] = set()
        for snap in self._snapshots:
            if snap.get('start_binding') and snap.get('end_binding'):
                affected.add(snap['start_binding'])
                affected.add(snap['end_binding'])
        if affected:
            document.update_bindings(affected)

    def undo(self, document: Document) -> None:
        affected: set[str] = set()
        for snap in self._snapshots:
            if snap.get('start_binding') and snap.get('end_binding'):
                affected.add(snap['start_binding'])
                affected.add(snap['end_binding'])
        document.apply([DeleteShape(shape_id=s['id']) for s in reversed(self._snapshots)])
        if affected:
            document.update_bindings(affected)


class DeleteShapesCommand(Command):
    """Removes one or more shapes while preserving z-index keys and arrow bindings on undo."""

    def __init__(self, document: Document, shape_ids: list[str]):
        document._ensure_z_indices()
        id_set = set(shape_ids)
        self._snapshots = [s.to_dict() for s in document.shapes if s.id in id_set]
        self._inverses: list | None = None

    def do(self, document: Document) -> None:
        self._inverses = document.apply([DeleteShape(shape_id=s['id']) for s in self._snapshots])
        affected: set[str] = set()
        for snap in self._snapshots:
            if snap.get('start_binding') and snap.get('end_binding'):
                affected.add(snap['start_binding'])
                affected.add(snap['end_binding'])
        if affected:
            document.update_bindings(affected)

    def undo(self, document: Document) -> None:
        if self._inverses is not None:
            document.apply(self._inverses)
        else:
            document.apply([CreateShape(shape_id=s['id'], data=s) for s in self._snapshots])
        affected: set[str] = set()
        for snap in self._snapshots:
            if snap.get('start_binding') and snap.get('end_binding'):
                affected.add(snap['start_binding'])
                affected.add(snap['end_binding'])
        if affected:
            document.update_bindings(affected)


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
        document.apply([
            UpdateShape(shape_id=sid, fields=tf.to_fields())
            for sid, tf in self._after.items()
        ])

    def undo(self, document: Document) -> None:
        document.apply([
            UpdateShape(shape_id=sid, fields=tf.to_fields())
            for sid, tf in self._before.items()
        ])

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
        document.apply([
            UpdateShape(shape_id=sid, fields={'style': style.to_dict()})
            for sid, style in self._after.items()
        ])

    def undo(self, document: Document) -> None:
        document.apply([
            UpdateShape(shape_id=sid, fields={'style': style.to_dict()})
            for sid, style in self._before.items()
        ])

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
        text, width, height = self._after
        document.apply([
            UpdateShape(
                shape_id=self._shape_id,
                fields={'text': text, 'width': width, 'height': height},
            )
        ])

    def undo(self, document: Document) -> None:
        text, width, height = self._before
        document.apply([
            UpdateShape(
                shape_id=self._shape_id,
                fields={'text': text, 'width': width, 'height': height},
            )
        ])


class ReorderShapesCommand(Command):
    """Changes z-ordering of shapes using fractional-index keys."""

    def __init__(self, before_order: list[str], after_order: list[str]):
        self._before_order = list(before_order)
        self._after_order = list(after_order)

    def do(self, document: Document) -> None:
        document.reorder_by_ids(self._after_order)

    def undo(self, document: Document) -> None:
        document.reorder_by_ids(self._before_order)


class ChangeCurveCommand(Command):
    """Updates an arrow's ``curve_offset``."""

    def __init__(self, shape_id: str, before: float, after: float):
        self._shape_id = shape_id
        self._before = before
        self._after = after

    def do(self, document: Document) -> None:
        document.apply([UpdateShape(shape_id=self._shape_id, fields={'curve_offset': self._after})])

    def undo(self, document: Document) -> None:
        document.apply([UpdateShape(shape_id=self._shape_id, fields={'curve_offset': self._before})])


class UpdateFieldsCommand(Command):
    """Generic undoable field patch routed through ``Document.apply``."""

    def __init__(
        self,
        before: dict[str, dict],
        after: dict[str, dict],
    ):
        self._before = {sid: dict(fields) for sid, fields in before.items()}
        self._after = {sid: dict(fields) for sid, fields in after.items()}

    def do(self, document: Document) -> None:
        document.apply([
            UpdateShape(shape_id=sid, fields=fields)
            for sid, fields in self._after.items()
        ])

    def undo(self, document: Document) -> None:
        document.apply([
            UpdateShape(shape_id=sid, fields=fields)
            for sid, fields in self._before.items()
        ])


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
        command.do(document)
        self.record(command)

    def record(self, command: Command) -> None:
        self._redo_stack.clear()
        if self._undo_stack and self._undo_stack[-1].coalesce(command):
            return
        self._undo_stack.append(command)
        if len(self._undo_stack) > self._max_depth:
            self._undo_stack.pop(0)

    def undo(self, document: Document) -> bool:
        if not self._undo_stack:
            return False
        command = self._undo_stack.pop()
        command.undo(document)
        self._redo_stack.append(command)
        return True

    def redo(self, document: Document) -> bool:
        if not self._redo_stack:
            return False
        command = self._redo_stack.pop()
        command.do(document)
        self._undo_stack.append(command)
        return True

    def clear(self) -> None:
        self._undo_stack.clear()
        self._redo_stack.clear()
