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

    def test_task2_shape_text_wrap_growth_and_zoom_alignment(self):
        from chalkboard.canvas.renderer import measure_shape_text_height, measure_wrapped_text_height
        from chalkboard.core.interaction import (
            compute_shape_text_height,
            editor_screen_rect,
            shape_text_font_size,
            shape_text_inner_rect,
        )

        rect = new_shape(ShapeType.RECTANGLE, 100.0, 200.0, 120.0, 50.0)
        multiline = 'Line one\nLine two\nLine three\nLine four\nLine five'
        grown_h = measure_shape_text_height(rect, multiline)
        self.assertGreater(grown_h, rect.height)

        # Core helper requires Pango-measured height (no character-count fallback)
        with self.assertRaises(ValueError):
            compute_shape_text_height(rect, multiline)

        # Short text must not shrink a box that already fits it
        tall_rect = new_shape(ShapeType.RECTANGLE, 100.0, 200.0, 120.0, 60.0)
        self.assertEqual(measure_shape_text_height(tall_rect, 'Hi'), tall_rect.height)

        # Wide letters wrap taller than the same count of narrow letters
        wide_h = measure_wrapped_text_height('W' * 24, 100.0, 16.0, 'sans', 'center')
        narrow_h = measure_wrapped_text_height('i' * 24, 100.0, 16.0, 'sans', 'center')
        self.assertGreater(wide_h, narrow_h)

        # Long unbroken word and Devanagari (Hindi) text grow taller than 1 line
        one_line_h = measure_wrapped_text_height('a', 100.0, 16.0, 'sans', 'center')
        long_word_h = measure_wrapped_text_height('Supercalifragilisticexpialidocious', 100.0, 16.0, 'sans', 'center')
        self.assertGreater(long_word_h, one_line_h)

        hindi = 'नमस्ते दुनिया यह एक लंबा हिंदी वाक्य है जो कई पंक्तियों में लपेटा जाएगा'
        hindi_h = measure_wrapped_text_height(hindi, 100.0, 16.0, 'sans', 'center')
        self.assertGreater(hindi_h, one_line_h)

        # Explicit newlines increase height even with short/empty lines
        explicit_h = measure_wrapped_text_height('a\n\nb\nc', 200.0, 16.0, 'sans', 'center')
        self.assertGreater(explicit_h, one_line_h * 3.0)

        # Editor rect stays aligned with world inner rect across zoom levels
        inner = shape_text_inner_rect(rect)
        font_sz = shape_text_font_size(rect)
        for zoom in (0.25, 0.5, 1.0, 2.0, 2.5, 4.0):
            cam = Camera(x=50.0, y=100.0, zoom=zoom)
            sx, sy, sw, sh, font_px = editor_screen_rect(inner, cam, font_sz)
            expected_sx, expected_sy = cam.world_to_screen(inner[0], inner[1])
            self.assertAlmostEqual(sx, expected_sx, places=6)
            self.assertAlmostEqual(sy, expected_sy, places=6)
            self.assertAlmostEqual(sw, max(24.0, inner[2] * zoom), places=6)
            self.assertAlmostEqual(sh, max(24.0, inner[3] * zoom), places=6)
            self.assertAlmostEqual(font_px, max(8.0, font_sz * zoom), places=6)

    def test_task2_text_ownership_single_undo_and_exports(self):
        from chalkboard.canvas.renderer import measure_shape_text_height
        from chalkboard.core.changes import UpdateShape
        from chalkboard.core.history import UpdateTextCommand
        from chalkboard.io.json import dumps_document, loads_document
        from chalkboard.io.png import export_png_bytes

        for stype in (ShapeType.RECTANGLE, ShapeType.ELLIPSE, ShapeType.DIAMOND):
            doc = Document()
            history = History()
            shape = new_shape(stype, 40.0, 40.0, 120.0, 60.0)
            doc.add_shape(shape)

            # One editing session (with live height growth) = one undo step
            before = ('', shape.width, shape.height)
            new_text = 'First line\nSecond line\nThird line\nFourth line'
            new_h = measure_shape_text_height(shape, new_text)
            history.execute(UpdateTextCommand(shape.id, before, (new_text, shape.width, new_h)), doc)

            edited = doc.get_shape(shape.id)
            self.assertEqual(edited.text, new_text)
            self.assertGreater(edited.height, 60.0)

            # Text moves, copies, and deletes with its shape
            doc.apply([UpdateShape(shape_id=shape.id, fields={'x': 120.0, 'y': 90.0})])
            self.assertEqual(doc.get_shape(shape.id).text, new_text)
            cloned = doc.get_shape(shape.id).clone(dx=10.0, dy=10.0, new_id=True)
            self.assertEqual(cloned.text, new_text)

            # Save/reopen JSON preserves multi-line shape text
            loaded, _cam = loads_document(dumps_document(doc))
            self.assertEqual(loaded.get_shape(shape.id).text, new_text)

            # SVG exports multi-line tspans matching Pango wrapping and PNG exports cleanly
            svg = export_svg_string(doc)
            root = ET.fromstring(svg)
            self.assertIn('<tspan', svg)
            full_svg_text = ''.join(root.itertext())
            self.assertIn('First line', full_svg_text)
            self.assertIn('Fourth line', full_svg_text)
            png = export_png_bytes(doc, scale=1)
            self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n'))

            # Undo restores exact pre-edit text and height in one step
            history.undo(doc)
            reverted = doc.get_shape(shape.id)
            self.assertEqual(reverted.text, '')
            self.assertEqual(reverted.height, 60.0)


if __name__ == '__main__':
    unittest.main()
