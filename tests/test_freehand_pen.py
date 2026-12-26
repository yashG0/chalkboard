# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

import cairo

from chalkboard.canvas.renderer import render_scene
from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.freehand import (
    has_variable_pressure,
    pressure_stroke_width,
    simplify_points_with_pressures,
)
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import Style
from chalkboard.io.json import dumps_document, loads_document
from chalkboard.io.svg import export_svg_string


class TestFreehandPenAndHighlighter(unittest.TestCase):
    def test_simplify_points_preserves_aligned_pressures(self):
        pts = [(0.0, 0.0), (5.0, 0.0), (10.0, 0.1), (15.0, 0.0), (20.0, 0.0)]
        press = [0.2, 0.4, 0.6, 0.8, 1.0]
        out_pts, out_press = simplify_points_with_pressures(pts, press, epsilon=0.8)
        self.assertEqual(out_pts, [(0.0, 0.0), (20.0, 0.0)])
        self.assertEqual(out_press, [0.2, 1.0])

    def test_pressure_mapping_and_detection(self):
        self.assertFalse(has_variable_pressure([0.5, 0.5, 0.5]))
        self.assertTrue(has_variable_pressure([0.2, 0.5, 0.9]))
        self.assertLess(pressure_stroke_width(4.0, 0.1), pressure_stroke_width(4.0, 0.9))

    def test_iterative_rdp_handles_long_stroke(self):
        pts = [(float(i), float((i % 3) * 0.2)) for i in range(1500)]
        press = [0.5] * len(pts)
        out_pts, out_press = simplify_points_with_pressures(pts, press, epsilon=0.8)
        self.assertLess(len(out_pts), len(pts))
        self.assertEqual(len(out_pts), len(out_press))

    def test_highlighter_and_pressure_round_trip_json(self):
        hl = new_shape(
            ShapeType.FREEHAND,
            10,
            20,
            points=[(0.0, 0.0), (50.0, 10.0), (100.0, 5.0)],
            is_highlighter=True,
            style=Style(stroke='#f9f06b', stroke_width=3.0),
        )
        pen = new_shape(
            ShapeType.FREEHAND,
            10,
            40,
            points=[(0.0, 0.0), (30.0, 10.0), (60.0, -5.0)],
            pressures=[0.2, 0.8, 0.4],
        )
        doc = Document(shapes=[hl, pen])
        loaded, _cam = loads_document(dumps_document(doc))
        self.assertTrue(loaded.get_shape(hl.id).is_highlighter)
        self.assertEqual(loaded.get_shape(pen.id).pressures, [0.2, 0.8, 0.4])

    def test_render_highlighter_variable_pressure_and_eraser_trail(self):
        hl = new_shape(
            ShapeType.FREEHAND,
            20,
            40,
            points=[(0, 0), (60, 15), (120, 0)],
            is_highlighter=True,
            style=Style(stroke='#f9f06b', stroke_width=3.0),
        )
        pen = new_shape(
            ShapeType.FREEHAND,
            20,
            90,
            points=[(0, 0), (40, 20), (80, -10), (130, 15)],
            pressures=[0.1, 0.9, 0.3, 0.8],
            style=Style(stroke='#3584e4', stroke_width=4.0),
        )
        cam = Camera(zoom=1.0)
        for dark in (False, True):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 240, 180)
            ctx = cairo.Context(surf)
            render_scene(
                ctx,
                cam,
                [hl, pen],
                240,
                180,
                dark=dark,
                eraser_trail=[(10, 10), (50, 50), (90, 80)],
            )
            self.assertGreater(sum(surf.get_data()), 0)

    def test_svg_exports_highlighter_translucent(self):
        hl = new_shape(
            ShapeType.FREEHAND,
            0,
            0,
            points=[(0, 0), (40, 20)],
            is_highlighter=True,
            style=Style(stroke='#f9f06b', stroke_width=2.0),
        )
        svg = export_svg_string(Document(shapes=[hl]))
        self.assertIn('opacity="0.380"', svg)
        self.assertIn('stroke-width="14.00"', svg)


if __name__ == '__main__':
    unittest.main()
