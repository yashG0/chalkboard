# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure-Python uniform-grid spatial index for fast viewport culling and hit-testing."""

from __future__ import annotations

import math

from .shape import Shape

DEFAULT_CELL_SIZE = 256.0
_MAX_CELLS_PER_SHAPE = 64


class SpatialGrid:
    """Maps world-space cells to z-order shape indices for O(visible) queries."""

    def __init__(self, cell_size: float = DEFAULT_CELL_SIZE):
        self._cell_size = max(32.0, float(cell_size))
        self._cells: dict[tuple[int, int], list[int]] = {}
        self._oversized: list[int] = []
        self._signature: tuple | None = None
        self._rev_key: tuple[int | None, int] | None = None
        self._rev_count: int = -1

    def _cell_range(self, rect: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
        x1, y1, x2, y2 = rect
        cs = self._cell_size
        return (
            math.floor(x1 / cs),
            math.floor(y1 / cs),
            math.floor(x2 / cs),
            math.floor(y2 / cs),
        )

    @staticmethod
    def _shape_signature(shapes: list[Shape]) -> tuple:
        return (
            len(shapes),
            tuple(
                (
                    s.id,
                    s.x,
                    s.y,
                    s.width,
                    s.height,
                    s.rotation,
                    s.curve_offset,
                    s.style.stroke_width,
                    s.start_arrow,
                    s.end_arrow,
                )
                for s in shapes
            ),
        )

    def ensure_indexed(
        self,
        shapes: list[Shape],
        *,
        revision: int | None = None,
        doc_key: int | None = None,
    ) -> None:
        """Rebuild the grid only when the document revision or shape signature changed."""
        if revision is not None:
            key = (doc_key, revision)
            if key == self._rev_key and len(shapes) == self._rev_count:
                return
            self.rebuild(shapes)
            self._rev_key = key
            self._rev_count = len(shapes)
            self._signature = None
            return
        sig = self._shape_signature(shapes)
        if sig == self._signature:
            return
        self.rebuild(shapes)
        self._signature = sig
        self._rev_key = None
        self._rev_count = -1

    def rebuild(self, shapes: list[Shape]) -> None:
        cells: dict[tuple[int, int], list[int]] = {}
        oversized: list[int] = []
        for idx, shape in enumerate(shapes):
            x1, y1, x2, y2 = shape.bounding_box()
            cx1, cy1, cx2, cy2 = self._cell_range((x1, y1, x2, y2))
            count = (cx2 - cx1 + 1) * (cy2 - cy1 + 1)
            if count > _MAX_CELLS_PER_SHAPE:
                oversized.append(idx)
                continue
            for cx in range(cx1, cx2 + 1):
                for cy in range(cy1, cy2 + 1):
                    bucket = cells.get((cx, cy))
                    if bucket is None:
                        cells[(cx, cy)] = [idx]
                    else:
                        bucket.append(idx)
        self._cells = cells
        self._oversized = oversized

    def query_indices(self, rect: tuple[float, float, float, float]) -> list[int]:
        """Return unique candidate shape indices intersecting ``rect``, sorted in z-order."""
        cx1, cy1, cx2, cy2 = self._cell_range(rect)
        seen: set[int] = set(self._oversized)
        for cx in range(cx1, cx2 + 1):
            for cy in range(cy1, cy2 + 1):
                bucket = self._cells.get((cx, cy))
                if bucket:
                    seen.update(bucket)
        return sorted(seen)

    def query_point_indices(self, wx: float, wy: float, tolerance: float = 0.0) -> list[int]:
        """Return candidate shape indices near ``(wx, wy)`` sorted in z-order."""
        return self.query_indices((wx - tolerance, wy - tolerance, wx + tolerance, wy + tolerance))
