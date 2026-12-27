# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests for v2.4.0 click-stability and self-snap prevention."""

import unittest

from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.history import ShapeTransform
from chalkboard.core.interaction import DRAG_THRESHOLD_PX, is_drag_past_threshold
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.snapping import compute_snap, snap_candidate_shapes


class TestClickStabilityHelpers(unittest.TestCase):
    def test_drag_threshold_deadzone(self):
        self.assertFalse(is_drag_past_threshold(0.0, 0.0))
        self.assertFalse(is_drag_past_threshold(1.5, 1.5))
        self.assertFalse(is_drag_past_threshold(DRAG_THRESHOLD_PX - 0.1, 0.0))
        self.assertTrue(is_drag_past_threshold(DRAG_THRESHOLD_PX, 0.0))
        self.assertTrue(is_drag_past_threshold(3.0, 3.0))

    def test_snap_candidates_exclude_self_bound_connectors_and_freehand(self):
        diamond = new_shape(ShapeType.DIAMOND, 0, 0, 120, 120)
        rect = new_shape(ShapeType.RECTANGLE, 260, 20, 180, 80)
        bound_arrow = new_shape(
            ShapeType.ARROW,
            120,
            60,
            140,
            0,
            start_binding=diamond.id,
            end_binding=rect.id,
        )
        other_arrow = new_shape(ShapeType.ARROW, 500, 100, 80, 0)
        stroke = new_shape(ShapeType.FREEHAND, 0, 200, 50, 20, points=[(0, 0), (50, 20)])

        shapes = [diamond, rect, bound_arrow, other_arrow, stroke]
        candidates = snap_candidate_shapes(shapes, {diamond.id})
        cand_ids = {s.id for s in candidates}

        self.assertNotIn(diamond.id, cand_ids)
        self.assertNotIn(bound_arrow.id, cand_ids)
        self.assertNotIn(stroke.id, cand_ids)
        self.assertIn(rect.id, cand_ids)
        self.assertIn(other_arrow.id, cand_ids)

    def test_compute_snap_ignores_excluded_bound_arrow(self):
        diamond = new_shape(ShapeType.DIAMOND, 0, 3, 120, 120)
        # Keep rect far away vertically (200..280 vs 3..123) so only the bound arrow is near diamond.
        rect = new_shape(ShapeType.RECTANGLE, 260, 200, 180, 80)
        # Arrow slightly offset from diamond center (y=60 vs diamond center y=63)
        bound_arrow = new_shape(
            ShapeType.ARROW,
            120,
            60,
            140,
            0,
            start_binding=diamond.id,
            end_binding=rect.id,
        )
        # Without filtering, the bound arrow causes a spurious snap (-3 px vertically).
        _raw_dx, raw_dy, raw_guides = compute_snap(
            diamond.normalized_bounds(),
            [rect, bound_arrow],
            threshold=6.0,
        )
        self.assertEqual(raw_dy, -3.0)
        self.assertTrue(raw_guides)

        candidates = snap_candidate_shapes([diamond, rect, bound_arrow], {diamond.id})
        sdx, sdy, guides = compute_snap(diamond.normalized_bounds(), candidates, threshold=6.0)
        self.assertEqual((sdx, sdy), (0.0, 0.0))
        self.assertEqual(guides, [])


class TestCanvasClickJitter(unittest.TestCase):
    def test_click_jitter_under_threshold_does_not_shift_or_create_undo(self):
        import gi

        gi.require_version('Gtk', '4.0')
        gi.require_version('Adw', '1')
        from chalkboard.canvas.widget import ChalkboardCanvas

        canvas = ChalkboardCanvas()
        canvas.camera = Camera(x=0.0, y=0.0, zoom=1.0)
        doc = Document()
        # Misaligned by 3px vertically (inside the 6px snap threshold!)
        diamond = new_shape(ShapeType.DIAMOND, 0, 3, 120, 120)
        rect = new_shape(ShapeType.RECTANGLE, 260, 20, 180, 80)
        arrow = new_shape(
            ShapeType.ARROW,
            0,
            0,
            10,
            10,
            start_binding=diamond.id,
            end_binding=rect.id,
        )
        doc.add_shape(diamond)
        doc.add_shape(rect)
        doc.add_shape(arrow)
        doc.update_bindings()
        diamond = doc.get_shape(diamond.id)
        rect = doc.get_shape(rect.id)
        arrow = doc.get_shape(arrow.id)
        canvas.document = doc
        canvas.selected_ids = {diamond.id}

        before_pos = (diamond.x, diamond.y)
        before_arrow = (arrow.x, arrow.y, arrow.width, arrow.height)

        try:
            # Simulate entering move on press with tiny 1.5px jitter
            canvas._interaction = 'move'
            canvas._drag_start_screen = (60.0, 63.0)
            canvas._drag_start_world = (60.0, 63.0)
            canvas._move_started = False
            canvas._pending_alt_duplicate = True
            canvas._move_origins = {diamond.id: (diamond.x, diamond.y)}
            canvas._transform_before = {diamond.id: ShapeTransform.from_shape(diamond)}

            canvas._apply_drag_at_screen(61.5, 64.0)
            self.assertFalse(canvas._move_started)
            self.assertEqual((diamond.x, diamond.y), before_pos)
            self.assertEqual((arrow.x, arrow.y, arrow.width, arrow.height), before_arrow)
            self.assertEqual(canvas._snap_guides, [])
            self.assertEqual(len(doc.shapes), 3)  # Alt-click did not duplicate

            canvas._on_drag_end(None, 1.5, 1.0)
            self.assertEqual((diamond.x, diamond.y), before_pos)
            self.assertFalse(canvas.history.can_undo)
            self.assertEqual(len(doc.shapes), 3)

            # Now simulate a real drag past threshold (20px right, 10px down)
            canvas._interaction = 'move'
            canvas._drag_start_screen = (60.0, 63.0)
            canvas._drag_start_world = (60.0, 63.0)
            canvas._move_started = False
            canvas._pending_alt_duplicate = False
            canvas._move_origins = {diamond.id: (diamond.x, diamond.y)}
            canvas._transform_before = {diamond.id: ShapeTransform.from_shape(diamond)}

            canvas._apply_drag_at_screen(80.0, 73.0)
            self.assertTrue(canvas._move_started)
            self.assertAlmostEqual(diamond.x, before_pos[0] + 20.0, places=4)
            canvas._on_drag_end(None, 20.0, 10.0)
            self.assertTrue(canvas.history.can_undo)
        finally:
            canvas._stop_autoscroll()


if __name__ == '__main__':
    unittest.main()
