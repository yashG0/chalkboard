# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent snapping guides, alignment, and distribution helpers."""

from dataclasses import dataclass
from typing import Literal

from .history import ShapeTransform
from .shape import Shape


@dataclass(frozen=True)
class SnapGuide:
    """A temporary alignment guide line in world coordinates."""

    orientation: Literal['v', 'h']
    position: float
    start: float
    end: float


def _edges_x(bounds: tuple[float, float, float, float]) -> tuple[float, float, float]:
    x1, _y1, x2, _y2 = bounds
    return (x1, (x1 + x2) / 2.0, x2)


def _edges_y(bounds: tuple[float, float, float, float]) -> tuple[float, float, float]:
    _x1, y1, _x2, y2 = bounds
    return (y1, (y1 + y2) / 2.0, y2)


def compute_snap(
    moving_bounds: tuple[float, float, float, float],
    other_shapes: list[Shape],
    threshold: float = 6.0,
) -> tuple[float, float, list[SnapGuide]]:
    """Compute snap delta ``(dx, dy)`` and visible guides against ``other_shapes``."""
    mx1, my1, mx2, my2 = moving_bounds
    m_xs = _edges_x(moving_bounds)
    m_ys = _edges_y(moving_bounds)

    best_dx: float | None = None
    best_x_dist = threshold + 1e-9
    best_x_guide: SnapGuide | None = None

    best_dy: float | None = None
    best_y_dist = threshold + 1e-9
    best_y_guide: SnapGuide | None = None

    for other in other_shapes:
        ob = other.normalized_bounds()
        ox1, oy1, ox2, oy2 = ob
        o_xs = _edges_x(ob)
        o_ys = _edges_y(ob)

        for mx in m_xs:
            for ox in o_xs:
                dist = abs(ox - mx)
                if dist < best_x_dist:
                    best_x_dist = dist
                    best_dx = ox - mx
                    best_x_guide = SnapGuide(
                        orientation='v',
                        position=ox,
                        start=min(my1, oy1) - 16.0,
                        end=max(my2, oy2) + 16.0,
                    )

        for my in m_ys:
            for oy in o_ys:
                dist = abs(oy - my)
                if dist < best_y_dist:
                    best_y_dist = dist
                    best_dy = oy - my
                    best_y_guide = SnapGuide(
                        orientation='h',
                        position=oy,
                        start=min(mx1, ox1) - 16.0,
                        end=max(mx2, ox2) + 16.0,
                    )

    guides: list[SnapGuide] = []
    if best_x_guide is not None:
        guides.append(best_x_guide)
    if best_y_guide is not None:
        guides.append(best_y_guide)
    return (best_dx or 0.0, best_dy or 0.0, guides)


def _is_bound_connector(shape: Shape) -> bool:
    return shape.start_binding is not None or shape.end_binding is not None


def snap_candidate_shapes(all_shapes: list[Shape], moving_ids: set[str]) -> list[Shape]:
    """Return shapes eligible as snap targets while dragging ``moving_ids``.

    Excludes the moving shapes themselves, freehand strokes, and any line/arrow
    connector bound to a moving shape so a shape never snaps onto its own arrow.
    """
    from .shape import ShapeType

    return [
        s
        for s in all_shapes
        if s.id not in moving_ids
        and s.type != ShapeType.FREEHAND
        and not (
            s.type in (ShapeType.ARROW, ShapeType.LINE)
            and (s.start_binding in moving_ids or s.end_binding in moving_ids)
        )
    ]


def compute_alignment_transforms(
    shapes: list[Shape],
    mode: str,
) -> tuple[dict[str, ShapeTransform], dict[str, ShapeTransform]]:
    """Return ``(before, after)`` transforms to align ``shapes`` by ``mode``.

    Bound connectors are excluded so they stay anchored to their target shapes.
    """
    candidates = [s for s in shapes if not _is_bound_connector(s)]
    if len(candidates) < 2:
        return {}, {}

    bounds_map = {s.id: s.normalized_bounds() for s in candidates}
    min_x = min(b[0] for b in bounds_map.values())
    max_x = max(b[2] for b in bounds_map.values())
    min_y = min(b[1] for b in bounds_map.values())
    max_y = max(b[3] for b in bounds_map.values())
    mid_x = (min_x + max_x) / 2.0
    mid_y = (min_y + max_y) / 2.0

    before: dict[str, ShapeTransform] = {}
    after: dict[str, ShapeTransform] = {}

    for s in candidates:
        if s.locked:
            continue
        x1, y1, x2, y2 = bounds_map[s.id]
        dx = 0.0
        dy = 0.0
        if mode == 'left':
            dx = min_x - x1
        elif mode == 'center_x':
            dx = mid_x - (x1 + x2) / 2.0
        elif mode == 'right':
            dx = max_x - x2
        elif mode == 'top':
            dy = min_y - y1
        elif mode == 'center_y':
            dy = mid_y - (y1 + y2) / 2.0
        elif mode == 'bottom':
            dy = max_y - y2
        else:
            raise ValueError(f'unknown alignment mode: {mode!r}')

        if abs(dx) > 1e-6 or abs(dy) > 1e-6:
            before[s.id] = ShapeTransform.from_shape(s)
            after[s.id] = ShapeTransform(
                x=s.x + dx,
                y=s.y + dy,
                width=s.width,
                height=s.height,
                rotation=s.rotation,
            )

    return before, after


def compute_distribution_transforms(
    shapes: list[Shape],
    axis: Literal['h', 'v'],
) -> tuple[dict[str, ShapeTransform], dict[str, ShapeTransform]]:
    """Return ``(before, after)`` transforms to evenly space 3+ ``shapes``."""
    unlocked = [s for s in shapes if not s.locked and not _is_bound_connector(s)]
    if len(unlocked) < 3:
        return {}, {}

    if axis == 'h':
        ordered = sorted(unlocked, key=lambda s: s.normalized_bounds()[0])
        bounds = [s.normalized_bounds() for s in ordered]
        first_start = bounds[0][0]
        last_end = bounds[-1][2]
        total_span = sum(b[2] - b[0] for b in bounds)
        gap = (last_end - first_start - total_span) / (len(ordered) - 1)
        cursor = first_start
        before: dict[str, ShapeTransform] = {}
        after: dict[str, ShapeTransform] = {}
        for s, b in zip(ordered, bounds):
            dx = cursor - b[0]
            if abs(dx) > 1e-6:
                before[s.id] = ShapeTransform.from_shape(s)
                after[s.id] = ShapeTransform(
                    x=s.x + dx,
                    y=s.y,
                    width=s.width,
                    height=s.height,
                    rotation=s.rotation,
                )
            cursor += (b[2] - b[0]) + gap
        return before, after

    if axis == 'v':
        ordered = sorted(unlocked, key=lambda s: s.normalized_bounds()[1])
        bounds = [s.normalized_bounds() for s in ordered]
        first_start = bounds[0][1]
        last_end = bounds[-1][3]
        total_span = sum(b[3] - b[1] for b in bounds)
        gap = (last_end - first_start - total_span) / (len(ordered) - 1)
        cursor = first_start
        before = {}
        after = {}
        for s, b in zip(ordered, bounds):
            dy = cursor - b[1]
            if abs(dy) > 1e-6:
                before[s.id] = ShapeTransform.from_shape(s)
                after[s.id] = ShapeTransform(
                    x=s.x,
                    y=s.y + dy,
                    width=s.width,
                    height=s.height,
                    rotation=s.rotation,
                )
            cursor += (b[3] - b[1]) + gap
        return before, after

    raise ValueError(f'unknown distribution axis: {axis!r}')
