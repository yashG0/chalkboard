# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

import cairo

from chalkboard.canvas.renderer import render_scene
from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.freehand import points_bounds, simplify_points, smooth_midpoint_curves
from chalkboard.core.geometry import anchor_point_toward, shape_center
from chalkboard.core.hit_test import point_in_shape
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import StrokeStyle, Style


class TestFreehand(unittest.TestCase):
    def test_simplify_points_removes_collinear(self):
        pts = [(0.0, 0.0), (5.0, 0.0), (10.0, 0.1), (15.0, 0.0), (20.0, 0.0)]
        simplified = simplify_points(pts, epsilon=1.0)
        self.assertEqual(simplified, [(0.0, 0.0), (20.0, 0.0)])

    def test_points_bounds(self):
        self.assertEqual(points_bounds([(10, -5), (0, 20), (15, 3)]), (0, -5, 15, 20))

    def test_smooth_midpoint_curves(self):
        segs = smooth_midpoint_curves([(0, 0), (10, 20), (30, 0)])
        self.assertEqual(len(segs), 2)
        self.assertEqual(segs[0], ((10, 20), (20.0, 10.0)))


class TestArrowsBindingsAndLayers(unittest.TestCase):
    def test_arrow_defaults_and_hit_test(self):
        arrow = new_shape(ShapeType.ARROW, 0, 0, 100, 0)
        self.assertEqual(arrow.end_arrow, 'arrow')
        self.assertEqual(arrow.start_arrow, 'none')
        self.assertTrue(point_in_shape(arrow, 50, 2))

    def test_arrow_binding_follows_moved_shape(self):
        doc = Document()
        a = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 60, shape_id='a')
        b = new_shape(ShapeType.RECTANGLE, 200, 0, 100, 60, shape_id='b')
        arrow = new_shape(
            ShapeType.ARROW,
            0,
            0,
            10,
            10,
            start_binding='a',
            end_binding='b',
            shape_id='arr',
        )
        doc.shapes = [a, b, arrow]
        doc.update_bindings()

        expected_start = anchor_point_toward(a, *shape_center(b))
        expected_end = anchor_point_toward(b, *shape_center(a))
        self.assertAlmostEqual(arrow.x, expected_start[0], places=6)
        self.assertAlmostEqual(arrow.y, expected_start[1], places=6)
        self.assertAlmostEqual(arrow.x + arrow.width, expected_end[0], places=6)
        self.assertAlmostEqual(arrow.y + arrow.height, expected_end[1], places=6)

        b.move(50, 40)
        doc.update_bindings({'b'})
        from chalkboard.core.geometry import compute_connector_endpoints

        expected_start_moved, expected_end_moved = compute_connector_endpoints(a, b)
        self.assertAlmostEqual(arrow.x, expected_start_moved[0], places=6)
        self.assertAlmostEqual(arrow.y, expected_start_moved[1], places=6)
        self.assertAlmostEqual(arrow.x + arrow.width, expected_end_moved[0], places=6)
        self.assertAlmostEqual(arrow.y + arrow.height, expected_end_moved[1], places=6)

    def test_layer_ordering_helpers(self):
        doc = Document()
        for sid in ('a', 'b', 'c'):
            doc.add_shape(new_shape(ShapeType.RECTANGLE, 0, 0, 10, 10, shape_id=sid))

        self.assertEqual(doc.order_bring_to_front({'a'}), ['b', 'c', 'a'])
        self.assertEqual(doc.order_send_to_back({'c'}), ['c', 'a', 'b'])
        self.assertEqual(doc.order_bring_forward({'a'}), ['b', 'a', 'c'])
        self.assertEqual(doc.order_send_backward({'c'}), ['a', 'c', 'b'])


class TestStrokeStyleAndRendering(unittest.TestCase):
    def test_stroke_style_round_trip(self):
        s = Style(stroke='#3584e4', stroke_style=StrokeStyle.DASHED, opacity=0.6)
        self.assertEqual(Style.from_dict(s.to_dict()).stroke_style, StrokeStyle.DASHED)

    def test_render_arrow_freehand_text_and_dashes(self):
        shapes = [
            new_shape(
                ShapeType.ARROW,
                20,
                30,
                160,
                40,
                start_arrow='arrow',
                style=Style(stroke_style=StrokeStyle.DASHED, stroke_width=2.5),
            ),
            new_shape(
                ShapeType.FREEHAND,
                40,
                120,
                points=[(0, 0), (20, 15), (45, -10), (80, 20)],
                style=Style(stroke='#3584e4', stroke_style=StrokeStyle.DOTTED),
            ),
            new_shape(
                ShapeType.TEXT,
                60,
                180,
                120,
                28,
                text='Hello Chalkboard',
                font_size=18.0,
            ),
        ]
        cam = Camera(zoom=1.0)
        for dark in (False, True):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 260)
            ctx = cairo.Context(surf)
            render_scene(ctx, cam, shapes, 320, 260, dark=dark)
            self.assertGreater(sum(surf.get_data()), 0)

    def test_hit_test_freehand_and_text(self):
        fh = new_shape(ShapeType.FREEHAND, 10, 10, points=[(0, 0), (50, 0), (50, 50)])
        self.assertTrue(point_in_shape(fh, 35, 11))
        self.assertFalse(point_in_shape(fh, 15, 50))

        txt = new_shape(ShapeType.TEXT, 20, 20, 80, 24, text='Note')
        self.assertTrue(point_in_shape(txt, 50, 30))
        self.assertFalse(point_in_shape(txt, 200, 200))


if __name__ == '__main__':
    unittest.main()
