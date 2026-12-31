# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent document container with single ``apply(changes)`` path."""

from dataclasses import dataclass, field
import itertools
from typing import Any

from .changes import Change, CreateShape, DeleteShape, UpdateShape
from .fractional_index import generate_keys, key_between
from .shape import Shape, ShapeType, new_id
from .style import Style

_DOC_UID_SEQ = itertools.count(1)

_UPDATABLE_FIELDS = frozenset({
    'x',
    'y',
    'width',
    'height',
    'rotation',
    'z_index',
    'curve_offset',
    'style',
    'points',
    'pressures',
    'is_highlighter',
    'text',
    'font_size',
    'font_family',
    'text_align',
    'start_arrow',
    'end_arrow',
    'start_binding',
    'end_binding',
    'start_anchor',
    'end_anchor',
    'group_id',
    'locked',
    'asset_id',
    'table_title',
    'table_columns',
    'seed',
})


def _snapshot_field(shape: Shape, name: str) -> Any:
    value = getattr(shape, name)
    if name == 'style':
        return value.to_dict()
    if name == 'points':
        return [[px, py] for px, py in value]
    if name == 'table_columns':
        return [dict(col) for col in value]
    if name in ('start_anchor', 'end_anchor') and value is not None:
        return [value[0], value[1]]
    return value


def _apply_field(shape: Shape, name: str, value: Any) -> None:
    if name == 'style':
        shape.style = value.copy() if isinstance(value, Style) else Style.from_dict(value)
    elif name == 'points':
        shape.points = [(float(p[0]), float(p[1])) for p in value]
    elif name == 'table_columns':
        from .shape import normalize_table_columns

        shape.table_columns = normalize_table_columns(value)
    elif name in ('start_anchor', 'end_anchor'):
        if value is None:
            setattr(shape, name, None)
        else:
            setattr(shape, name, (float(value[0]), float(value[1])))
    else:
        setattr(shape, name, value)


def connector_lane_offsets(
    shapes: list[Shape],
    lane_spacing: float = 24.0,
) -> dict[str, float]:
    """Compute symmetric perpendicular lane offsets for parallel connectors.

    Arrows/lines sharing the same unordered pair of bound shapes spread cleanly
    into parallel tracks (e.g. ``[-12, +12]`` for 2, ``[-24, 0, +24]`` for 3).
    Single connectors always get ``0.0``.
    """
    groups: dict[frozenset[str], list[Shape]] = {}
    for shape in shapes:
        if (
            shape.type in (ShapeType.ARROW, ShapeType.LINE)
            and shape.start_binding
            and shape.end_binding
            and shape.start_binding != shape.end_binding
            and shape.start_anchor is None
            and shape.end_anchor is None
        ):
            key = frozenset((shape.start_binding, shape.end_binding))
            groups.setdefault(key, []).append(shape)
    offsets: dict[str, float] = {}
    for members in groups.values():
        count = len(members)
        if count == 1:
            offsets[members[0].id] = 0.0
            continue
        mid = (count - 1) / 2.0
        for idx, shape in enumerate(members):
            offsets[shape.id] = (idx - mid) * lane_spacing
    return offsets


@dataclass
class Document:
    """Holds shared board data only (no camera, selection, or active tool)."""

    name: str = 'Untitled Board'
    shapes: list[Shape] = field(default_factory=list)
    id: str = field(default_factory=new_id)

    def __post_init__(self) -> None:
        self._uid = next(_DOC_UID_SEQ)
        self._revision = 0
        self._ensure_z_indices()

    @property
    def uid(self) -> int:
        """Process-unique document instance ID (immune to GC ``id()`` reuse)."""
        return self._uid

    @property
    def revision(self) -> int:
        """Monotonic counter bumped whenever document geometry or shape membership changes."""
        return self._revision

    def bump_revision(self) -> None:
        """Mark the document as modified so caches such as ``SpatialGrid`` invalidate."""
        self._revision += 1

    def _ensure_z_indices(self) -> None:
        if not self.shapes:
            return
        if any(not s.z_index for s in self.shapes):
            keys = generate_keys(len(self.shapes))
            for shape, key in zip(self.shapes, keys):
                if not shape.z_index:
                    shape.z_index = key
        self._sort_shapes()

    def _sort_shapes(self) -> None:
        self.shapes.sort(key=lambda s: (s.z_index, s.id))

    def next_z_index(self) -> str:
        """Return a fractional-index key placed above all existing shapes."""
        if not self.shapes:
            return key_between(None, None)
        highest = max(s.z_index for s in self.shapes)
        return key_between(highest, None)

    def clone(self) -> 'Document':
        """Return an independent snapshot copy of this document and all its shapes."""
        return Document(
            name=self.name,
            id=self.id,
            shapes=[s.clone(new_id=False) for s in self.shapes],
        )

    def apply(self, changes: list[Change]) -> list[Change]:
        """Apply a sequence of change records and return their inverse records.

        This is the single authoritative mutation path for document state so
        local undo, future sync logs, and collaborative replays share identical
        semantics.
        """
        inverses: list[Change] = []
        needs_sort = False
        moved_or_deleted: set[str] = set()

        for change in changes:
            if isinstance(change, CreateShape):
                existing = self.get_shape(change.shape_id)
                if existing is not None:
                    prev_data = existing.to_dict()
                    self.shapes = [s for s in self.shapes if s.id != change.shape_id]
                    inverses.append(CreateShape(shape_id=change.shape_id, data=prev_data))
                else:
                    inverses.append(DeleteShape(shape_id=change.shape_id))

                payload = dict(change.data)
                payload['id'] = change.shape_id
                shape = Shape.from_dict(payload)
                if not shape.z_index:
                    shape.z_index = self.next_z_index()
                self.shapes.append(shape)
                needs_sort = True

            elif isinstance(change, UpdateShape):
                shape = self.get_shape(change.shape_id)
                if shape is None:
                    continue
                prev_fields: dict[str, Any] = {}
                for name, value in change.fields.items():
                    if name not in _UPDATABLE_FIELDS:
                        raise ValueError(f'field {name!r} is not updatable via UpdateShape')
                    prev_fields[name] = _snapshot_field(shape, name)
                    _apply_field(shape, name, value)
                    if name == 'z_index':
                        needs_sort = True
                if prev_fields:
                    inverses.append(UpdateShape(shape_id=change.shape_id, fields=prev_fields))
                    if {'x', 'y', 'width', 'height'} & prev_fields.keys():
                        moved_or_deleted.add(shape.id)

            elif isinstance(change, DeleteShape):
                shape = self.get_shape(change.shape_id)
                if shape is None:
                    continue
                inverses.append(CreateShape(shape_id=shape.id, data=shape.to_dict()))
                self.shapes = [s for s in self.shapes if s.id != change.shape_id]
                moved_or_deleted.add(change.shape_id)

            else:
                raise TypeError(f'unsupported change record: {change!r}')

        if needs_sort:
            self._sort_shapes()
        if moved_or_deleted:
            self._update_bindings_internal(moved_or_deleted, inverses=inverses)
        if inverses or needs_sort:
            self.bump_revision()

        inverses.reverse()
        return inverses

    def add_shape(self, shape: Shape) -> None:
        if not shape.z_index:
            shape.z_index = self.next_z_index()
        self.apply([CreateShape(shape_id=shape.id, data=shape.to_dict())])

    def remove_shape(self, shape_id: str) -> Shape | None:
        existing = self.get_shape(shape_id)
        if existing is None:
            return None
        self.apply([DeleteShape(shape_id=shape_id)])
        return existing

    def get_shape(self, shape_id: str) -> Shape | None:
        for shape in self.shapes:
            if shape.id == shape_id:
                return shape
        return None

    def clear(self) -> None:
        if self.shapes:
            self.apply([DeleteShape(shape_id=s.id) for s in self.shapes])

    def index_of(self, shape_id: str) -> int:
        """Return the sorted z-order index of ``shape_id``, or ``-1`` if absent."""
        for idx, shape in enumerate(self.shapes):
            if shape.id == shape_id:
                return idx
        return -1

    def insert_shape(self, index: int, shape: Shape) -> None:
        """Insert ``shape`` at visual position ``index`` using a fractional key."""
        self._ensure_z_indices()
        if not self.shapes:
            key = key_between(None, None)
        elif index <= 0:
            key = key_between(None, self.shapes[0].z_index)
        elif index >= len(self.shapes):
            key = key_between(self.shapes[-1].z_index, None)
        else:
            key = key_between(self.shapes[index - 1].z_index, self.shapes[index].z_index)
        data = shape.to_dict()
        data['z_index'] = key
        self.apply([CreateShape(shape_id=shape.id, data=data)])

    def shape_order(self) -> list[str]:
        self._sort_shapes()
        return [shape.id for shape in self.shapes]

    def reorder_by_ids(self, ordered_ids: list[str]) -> None:
        """Reorder shapes to match ``ordered_ids`` by assigning fresh z-keys."""
        by_id = {shape.id: shape for shape in self.shapes}
        final_order: list[str] = []
        seen: set[str] = set()
        for sid in ordered_ids:
            if sid in by_id and sid not in seen:
                final_order.append(sid)
                seen.add(sid)
        for shape in self.shapes:
            if shape.id not in seen:
                final_order.append(shape.id)

        keys = generate_keys(len(final_order))
        changes = [
            UpdateShape(shape_id=sid, fields={'z_index': key})
            for sid, key in zip(final_order, keys)
        ]
        if changes:
            self.apply(changes)

    def _keys_for_order(self, order: list[str]) -> dict[str, str]:
        keys = generate_keys(len(order))
        return dict(zip(order, keys))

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
        self._update_bindings_internal(moved_ids)

    def _update_bindings_internal(
        self,
        moved_ids: set[str] | None = None,
        *,
        inverses: list[Change] | None = None,
    ) -> None:
        from .geometry import compute_connector_endpoints, resolve_anchor_point

        lane_offsets = connector_lane_offsets(self.shapes)
        any_mutated = False
        for shape in self.shapes:
            if shape.type not in (ShapeType.ARROW, ShapeType.LINE):
                continue
            start_x, start_y = shape.x, shape.y
            end_x, end_y = shape.x + shape.width, shape.y + shape.height
            start_target = self.get_shape(shape.start_binding) if shape.start_binding else None
            end_target = self.get_shape(shape.end_binding) if shape.end_binding else None
            changed = False
            clear_start = bool(shape.start_binding and start_target is None)
            clear_end = bool(shape.end_binding and end_target is None)
            needs_update = (
                moved_ids is None
                or (shape.start_binding is not None and shape.start_binding in moved_ids)
                or (shape.end_binding is not None and shape.end_binding in moved_ids)
            )

            if needs_update and start_target is not None and end_target is not None:
                (start_x, start_y), (end_x, end_y) = compute_connector_endpoints(
                    start_target,
                    end_target,
                    lane_offset=lane_offsets.get(shape.id, 0.0),
                    start_anchor=shape.start_anchor,
                    end_anchor=shape.end_anchor,
                )
                changed = True
            elif needs_update and start_target is not None:
                start_x, start_y = resolve_anchor_point(start_target, shape.start_anchor, end_x, end_y)
                changed = True
            elif needs_update and end_target is not None:
                end_x, end_y = resolve_anchor_point(end_target, shape.end_anchor, start_x, start_y)
                changed = True

            if changed or clear_start or clear_end:
                if inverses is not None:
                    prev_fields: dict[str, Any] = {}
                    if changed:
                        prev_fields['x'] = shape.x
                        prev_fields['y'] = shape.y
                        prev_fields['width'] = shape.width
                        prev_fields['height'] = shape.height
                    if clear_start:
                        prev_fields['start_binding'] = shape.start_binding
                        prev_fields['start_anchor'] = (
                            [shape.start_anchor[0], shape.start_anchor[1]]
                            if shape.start_anchor is not None
                            else None
                        )
                    if clear_end:
                        prev_fields['end_binding'] = shape.end_binding
                        prev_fields['end_anchor'] = (
                            [shape.end_anchor[0], shape.end_anchor[1]]
                            if shape.end_anchor is not None
                            else None
                        )
                    if prev_fields:
                        inverses.append(UpdateShape(shape_id=shape.id, fields=prev_fields))

            if changed:
                shape.x = start_x
                shape.y = start_y
                shape.width = end_x - start_x
                shape.height = end_y - start_y
                any_mutated = True
            if clear_start:
                shape.start_binding = None
                shape.start_anchor = None
                any_mutated = True
            if clear_end:
                shape.end_binding = None
                shape.end_anchor = None
                any_mutated = True
        if any_mutated:
            self.bump_revision()
