# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for tldraw-style parallel arrow lanes and draggable endpoint handles."""

import unittest

from chalkboard.core.document import Document, connector_lane_offsets
from chalkboard.core.geometry import compute_connector_endpoints, normalized_anchor_for_point
from chalkboard.core.history import AddShapesCommand, DeleteShapesCommand, History
from chalkboard.core.hit_test import hit_test_line_endpoint
from chalkboard.core.shape import Shape, ShapeType, new_shape


class TestParallelArrowLanes(unittest.TestCase):
    def test_stacked_bidirectional_arrows_separate_symmetrically(self):
        doc = Document()
        top = new_shape(ShapeType.RECTANGLE, 100, 0, 180, 60)
        bottom = new_shape(ShapeType.RECTANGLE, 120, 140, 200, 60)
        doc.add_shape(top)
        doc.add_shape(bottom)

        a1 = new_shape(ShapeType.ARROW, 0, 0, 10, 10, start_binding=top.id, end_binding=bottom.id)
        a2 = new_shape(ShapeType.ARROW, 0, 0, 10, 10, start_binding=bottom.id, end_binding=top.id)
        hist = History()
        hist.execute(AddShapesCommand([a1]), doc)
        # Single arrow stays dead-center at overlap midpoint (120..280 -> 200)
        self.assertAlmostEqual(doc.get_shape(a1.id).x, 200.0, places=4)
        self.assertAlmostEqual(doc.get_shape(a1.id).width, 0.0, places=4)

        # Adding a reverse arrow separates both symmetrically by 24 px
        hist.execute(AddShapesCommand([a2]), doc)
        g1 = doc.get_shape(a1.id)
        g2 = doc.get_shape(a2.id)
        self.assertAlmostEqual(g1.x, 188.0, places=4)
        self.assertAlmostEqual(g2.x, 212.0, places=4)
        self.assertAlmostEqual(g1.width, 0.0, places=4)
        self.assertAlmostEqual(g2.width, 0.0, places=4)

        # Undo re-centers the surviving arrow
        hist.undo(doc)
        self.assertAlmostEqual(doc.get_shape(a1.id).x, 200.0, places=4)

        # Redo separates them again
        hist.redo(doc)
        self.assertAlmostEqual(doc.get_shape(a1.id).x, 188.0, places=4)
        self.assertAlmostEqual(doc.get_shape(a2.id).x, 212.0, places=4)

        # Deleting one re-centers the other; undoing delete separates again
        hist.execute(DeleteShapesCommand(doc, [a1.id]), doc)
        self.assertAlmostEqual(doc.get_shape(a2.id).x, 200.0, places=4)
        hist.undo(doc)
        self.assertAlmostEqual(doc.get_shape(a1.id).x, 188.0, places=4)
        self.assertAlmostEqual(doc.get_shape(a2.id).x, 212.0, places=4)

    def test_three_parallel_arrows_and_side_by_side_clamping(self):
        doc = Document()
        left = new_shape(ShapeType.RECTANGLE, 0, 10, 100, 40)
        right = new_shape(ShapeType.RECTANGLE, 200, 10, 100, 40)
        doc.add_shape(left)
        doc.add_shape(right)
        arrows = [
            new_shape(ShapeType.ARROW, 0, 0, 10, 10, start_binding=left.id, end_binding=right.id)
            for _ in range(3)
        ]
        for arr in arrows:
            doc.add_shape(arr)
        offsets = connector_lane_offsets(doc.shapes)
        self.assertAlmostEqual(offsets[arrows[0].id], -24.0)
        self.assertAlmostEqual(offsets[arrows[1].id], 0.0)
        self.assertAlmostEqual(offsets[arrows[2].id], 24.0)

        doc.update_bindings()
        ys = [doc.get_shape(a.id).y for a in arrows]
        # Clamped neatly inside [10+8, 50-8] = [18, 42]
        self.assertAlmostEqual(ys[0], 18.0, places=4)
        self.assertAlmostEqual(ys[1], 30.0, places=4)
        self.assertAlmostEqual(ys[2], 42.0, places=4)

    def test_diagonal_bidirectional_arrows_shift_opposite_sides(self):
        a = new_shape(ShapeType.RECTANGLE, 0, 0, 80, 80)
        b = new_shape(ShapeType.RECTANGLE, 200, 200, 80, 80)
        s1, e1 = compute_connector_endpoints(a, b, lane_offset=-12.0)
        s2, e2 = compute_connector_endpoints(b, a, lane_offset=12.0)
        # Midpoints of the two connectors must be separated, never coincident
        m1 = ((s1[0] + e1[0]) / 2.0, (s1[1] + e1[1]) / 2.0)
        m2 = ((s2[0] + e2[0]) / 2.0, (s2[1] + e2[1]) / 2.0)
        self.assertGreater(((m1[0] - m2[0]) ** 2 + (m1[1] - m2[1]) ** 2) ** 0.5, 10.0)


class TestLineEndpointHitTesting(unittest.TestCase):
    def test_hits_start_end_respects_lock_and_shape_type(self):
        arr = new_shape(ShapeType.ARROW, 100, 200, 120, 0)
        self.assertEqual(hit_test_line_endpoint(arr, 102, 200, zoom=1.0), 'start')
        self.assertEqual(hit_test_line_endpoint(arr, 218, 201, zoom=1.0), 'end')
        self.assertIsNone(hit_test_line_endpoint(arr, 160, 200, zoom=1.0))

        arr.locked = True
        self.assertIsNone(hit_test_line_endpoint(arr, 100, 200, zoom=1.0))

        rect = new_shape(ShapeType.RECTANGLE, 100, 200, 120, 60)
        self.assertIsNone(hit_test_line_endpoint(rect, 100, 200, zoom=1.0))


class TestTldrawNormalizedAnchors(unittest.TestCase):
    def test_center_snaps_to_auto_and_off_center_stays_precise(self):
        box = new_shape(ShapeType.RECTANGLE, 100, 0, 200, 80)
        # Near center -> None (auto-center midline)
        self.assertIsNone(normalized_anchor_for_point(box, 200, 40))
        self.assertIsNone(normalized_anchor_for_point(box, 210, 44))
        # Left edge -> precise (0.15, ...)
        left = normalized_anchor_for_point(box, 130, 76)
        self.assertIsNotNone(left)
        self.assertAlmostEqual(left[0], 0.15, places=3)
        # Right edge -> precise (0.85, ...)
        right = normalized_anchor_for_point(box, 270, 76)
        self.assertIsNotNone(right)
        self.assertAlmostEqual(right[0], 0.85, places=3)

    def test_precise_arrows_do_not_teleport_and_scale_with_resize(self):
        doc = Document()
        top = new_shape(ShapeType.RECTANGLE, 100, 0, 200, 60)
        bottom = new_shape(ShapeType.RECTANGLE, 100, 140, 200, 60)
        doc.add_shape(top)
        doc.add_shape(bottom)

        a_left = new_shape(
            ShapeType.ARROW, 0, 0, 10, 10,
            start_binding=top.id, end_binding=bottom.id,
            start_anchor=(0.2, 1.0), end_anchor=(0.2, 0.0),
        )
        a_right = new_shape(
            ShapeType.ARROW, 0, 0, 10, 10,
            start_binding=bottom.id, end_binding=top.id,
            start_anchor=(0.8, 0.0), end_anchor=(0.8, 1.0),
        )
        doc.add_shape(a_left)
        doc.add_shape(a_right)
        # Precise arrows must NOT be pushed by auto-lane offsets
        offsets = connector_lane_offsets(doc.shapes)
        self.assertNotIn(a_left.id, offsets)
        self.assertNotIn(a_right.id, offsets)

        doc.update_bindings()
        self.assertAlmostEqual(doc.get_shape(a_left.id).x, 140.0, places=3)   # 100 + 0.2*200
        self.assertAlmostEqual(doc.get_shape(a_right.id).x, 260.0, places=3)  # 100 + 0.8*200

        # Resize top box wider: anchors scale proportionally!
        doc.get_shape(top.id).width = 400
        doc.update_bindings({top.id})
        self.assertAlmostEqual(doc.get_shape(a_left.id).x, 180.0, places=3)   # 100 + 0.2*400
        self.assertAlmostEqual(doc.get_shape(a_right.id).x + doc.get_shape(a_right.id).width, 420.0, places=3)

    def test_anchor_round_trip_and_backward_compat(self):
        auto_arr = new_shape(ShapeType.ARROW, 0, 0, 50, 50, start_binding='a', end_binding='b')
        auto_dict = auto_arr.to_dict()
        self.assertNotIn('start_anchor', auto_dict)
        self.assertNotIn('end_anchor', auto_dict)
        self.assertIsNone(Shape.from_dict(auto_dict).start_anchor)

        prec_arr = new_shape(
            ShapeType.ARROW, 0, 0, 50, 50,
            start_binding='a', end_binding='b',
            start_anchor=(0.25, 1.0), end_anchor=(0.75, 0.0),
        )
        restored = Shape.from_dict(prec_arr.to_dict())
        self.assertEqual(restored.start_anchor, (0.25, 1.0))
        self.assertEqual(restored.end_anchor, (0.75, 0.0))

    def test_deleting_target_clears_binding_and_anchor_and_undo_restores(self):
        doc = Document()
        a = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 60)
        b = new_shape(ShapeType.RECTANGLE, 0, 140, 100, 60)
        arr = new_shape(
            ShapeType.ARROW, 0, 0, 10, 10,
            start_binding=a.id, end_binding=b.id,
            start_anchor=(0.25, 1.0), end_anchor=(0.75, 0.0),
        )
        doc.add_shape(a)
        doc.add_shape(b)
        doc.add_shape(arr)
        hist = History()
        hist.execute(DeleteShapesCommand(doc, [b.id]), doc)
        self.assertIsNone(doc.get_shape(arr.id).end_binding)
        self.assertIsNone(doc.get_shape(arr.id).end_anchor)
        hist.undo(doc)
        self.assertEqual(doc.get_shape(arr.id).end_binding, b.id)
        self.assertEqual(doc.get_shape(arr.id).end_anchor, (0.75, 0.0))

    def test_vertical_arrow_texture_includes_wide_label_without_clipping(self):
        from chalkboard.canvas.renderer import ShapeRenderCache

        cache = ShapeRenderCache()
        arr = new_shape(
            ShapeType.ARROW,
            200,
            100,
            0,
            100,
            text='DirectWrite',
            font_size=12.0,
            font_family='draw',
        )
        tex, ox, _oy, tw, _th = cache.get_texture_entry(arr, dark=True, zoom=1.0, device_scale=1.0)
        self.assertIsNotNone(tex)
        # Wide label on a zero-width vertical arrow must expand the texture width past ~80 px
        self.assertGreater(tw, 80.0)
        self.assertLess(ox, 170.0)


if __name__ == '__main__':
    unittest.main()
