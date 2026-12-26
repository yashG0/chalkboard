# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
import xml.etree.ElementTree as ET

import cairo

from chalkboard.canvas.renderer import render_scene
from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.geometry import (
    anchor_point_toward,
    arrow_control_point,
    arrow_midpoint,
    project_curve_offset,
)
from chalkboard.core.history import ChangeCurveCommand, History
from chalkboard.core.hit_test import bend_handle_position, hit_test_bend_handle, point_in_shape
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import Style
from chalkboard.io.svg import export_svg_string


class TestCurvedArrowsAndAnchors(unittest.TestCase):
    def test_curve_control_midpoint_and_inverse_projection(self):
        cx, cy = arrow_control_point(0.0, 0.0, 100.0, 0.0, 40.0)
        self.assertAlmostEqual(cx, 50.0)
        self.assertAlmostEqual(cy, 40.0)

        mx, my = arrow_midpoint(0.0, 0.0, 100.0, 0.0, 40.0)
        self.assertAlmostEqual(mx, 50.0)
        self.assertAlmostEqual(my, 20.0)

        proj = project_curve_offset(0.0, 0.0, 100.0, 0.0, mx, my)
        self.assertAlmostEqual(proj, 40.0, places=6)

    def test_anchor_point_toward_stops_at_border(self):
        rect = new_shape(ShapeType.RECTANGLE, 0.0, 0.0, 100.0, 60.0)
        ax, ay = anchor_point_toward(rect, 300.0, 30.0, gap=4.0)
        self.assertAlmostEqual(ax, 104.0, places=6)
        self.assertAlmostEqual(ay, 30.0, places=6)

        ellipse = new_shape(ShapeType.ELLIPSE, 0.0, 0.0, 100.0, 60.0)
        ex, ey = anchor_point_toward(ellipse, 50.0, 200.0, gap=0.0)
        self.assertAlmostEqual(ex, 50.0, places=6)
        self.assertAlmostEqual(ey, 60.0, places=6)

        diamond = new_shape(ShapeType.DIAMOND, 0.0, 0.0, 100.0, 60.0)
        dx, dy = anchor_point_toward(diamond, -100.0, 30.0, gap=0.0)
        self.assertAlmostEqual(dx, 0.0, places=6)
        self.assertAlmostEqual(dy, 30.0, places=6)

    def test_curved_arrow_hit_test_and_bend_handle(self):
        arrow = new_shape(ShapeType.ARROW, 0.0, 0.0, 200.0, 0.0, curve_offset=80.0)
        mx, my = bend_handle_position(arrow)
        self.assertTrue(point_in_shape(arrow, mx, my))
        # Straight chord midpoint should miss a strongly curved arrow
        self.assertFalse(point_in_shape(arrow, 100.0, 0.0))
        self.assertTrue(hit_test_bend_handle(arrow, mx, my, zoom=1.0))

    def test_change_curve_command_undo_redo(self):
        doc = Document()
        history = History()
        arrow = new_shape(ShapeType.ARROW, 0, 0, 100, 0)
        doc.add_shape(arrow)
        history.execute(ChangeCurveCommand(arrow.id, 0.0, 55.0), doc)
        self.assertEqual(doc.get_shape(arrow.id).curve_offset, 55.0)
        history.undo(doc)
        self.assertEqual(doc.get_shape(arrow.id).curve_offset, 0.0)
        history.redo(doc)
        self.assertEqual(doc.get_shape(arrow.id).curve_offset, 55.0)


class TestLabelsAndRendering(unittest.TestCase):
    def test_render_curved_arrow_label_shape_text_and_preview(self):
        box = new_shape(
            ShapeType.RECTANGLE,
            20,
            40,
            120,
            80,
            style=Style(fill='#99c1f1'),
            text='Service API with wrapped text',
        )
        target = new_shape(ShapeType.ELLIPSE, 240, 40, 120, 80, text='DB')
        arrow = new_shape(
            ShapeType.ARROW,
            144,
            80,
            92,
            0,
            curve_offset=-45.0,
            text='HTTP/2',
            start_binding=box.id,
            end_binding=target.id,
        )
        doc = Document(shapes=[box, target, arrow])
        cam = Camera(zoom=1.0)
        for dark in (False, True):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 420, 220)
            ctx = cairo.Context(surf)
            render_scene(
                ctx,
                cam,
                doc.shapes,
                420,
                220,
                dark=dark,
                selected_ids={arrow.id},
                binding_preview_id=target.id,
            )
            self.assertGreater(sum(surf.get_data()), 0)

    def test_svg_exports_curved_arrow_and_labels(self):
        box = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 60, text='Box A')
        arrow = new_shape(ShapeType.ARROW, 100, 30, 120, 0, curve_offset=40.0, text='calls')
        svg = export_svg_string(Document(shapes=[box, arrow]))
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith('svg'))
        self.assertIn('Q ', svg)
        self.assertIn('Box A', svg)
        self.assertIn('calls', svg)


if __name__ == '__main__':
    unittest.main()
