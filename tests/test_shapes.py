# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

import cairo

from chalkboard.canvas.renderer import draw_shape, render_scene
from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import Style, parse_hex_color


class TestStyle(unittest.TestCase):
    def test_parse_hex_colors(self):
        self.assertIsNone(parse_hex_color(None))
        self.assertIsNone(parse_hex_color('transparent'))
        self.assertEqual(parse_hex_color('#fff'), (1.0, 1.0, 1.0, 1.0))
        self.assertEqual(parse_hex_color('#000000'), (0.0, 0.0, 0.0, 1.0))
        r, g, b, a = parse_hex_color('#3584e480')
        self.assertAlmostEqual(r, 0x35 / 255.0)
        self.assertAlmostEqual(g, 0x84 / 255.0)
        self.assertAlmostEqual(b, 0xE4 / 255.0)
        self.assertAlmostEqual(a, 0x80 / 255.0)

    def test_parse_invalid_color_raises(self):
        with self.assertRaises(ValueError):
            parse_hex_color('red')
        with self.assertRaises(ValueError):
            parse_hex_color('#12345')

    def test_style_round_trip_and_clamping(self):
        s = Style(stroke='#ff0000', fill='#00ff00', stroke_width=-3.0, opacity=2.5)
        self.assertEqual(s.stroke_width, 0.0)
        self.assertEqual(s.opacity, 1.0)
        self.assertEqual(Style.from_dict(s.to_dict()), s)


class TestShapesAndDocument(unittest.TestCase):
    def test_negative_dimensions_normalized_bounds(self):
        rect = new_shape(ShapeType.RECTANGLE, 100.0, 80.0, -40.0, -30.0)
        self.assertEqual(rect.normalized_bounds(), (60.0, 50.0, 100.0, 80.0))

    def test_bounding_box_includes_stroke_padding(self):
        rect = new_shape(
            ShapeType.RECTANGLE,
            10.0,
            20.0,
            100.0,
            50.0,
            style=Style(stroke_width=4.0),
        )
        self.assertEqual(rect.bounding_box(), (8.0, 18.0, 112.0, 72.0))

    def test_is_degenerate(self):
        self.assertTrue(new_shape(ShapeType.RECTANGLE, 0, 0, 1, 1).is_degenerate())
        self.assertFalse(new_shape(ShapeType.RECTANGLE, 0, 0, 50, 30).is_degenerate())
        self.assertTrue(new_shape(ShapeType.LINE, 0, 0, 0.5, 0.5).is_degenerate())
        self.assertFalse(new_shape(ShapeType.LINE, 0, 0, 10, 0).is_degenerate())

    def test_new_shape_copies_style(self):
        style = Style(stroke='#111111', fill='#ffffff')
        a = new_shape(ShapeType.ELLIPSE, 0, 0, 10, 10, style=style)
        style.stroke = '#ff0000'
        self.assertEqual(a.style.stroke, '#111111')

    def test_document_add_get_remove_clear(self):
        doc = Document()
        s1 = new_shape(ShapeType.RECTANGLE, 0, 0, 40, 20, shape_id='s1')
        s2 = new_shape(ShapeType.DIAMOND, 50, 50, 40, 40, shape_id='s2')
        doc.add_shape(s1)
        doc.add_shape(s2)
        self.assertEqual(doc.get_shape('s1').id, s1.id)
        self.assertEqual(doc.remove_shape('s1').id, s1.id)
        self.assertIsNone(doc.get_shape('s1'))
        doc.clear()
        self.assertEqual(len(doc.shapes), 0)

    def test_intersects_rect(self):
        rect = new_shape(ShapeType.RECTANGLE, 10, 10, 50, 50)
        self.assertTrue(rect.intersects_rect((0, 0, 20, 20)))
        self.assertFalse(rect.intersects_rect((100, 100, 200, 200)))


class TestRendering(unittest.TestCase):
    def test_render_all_shape_types_light_and_dark(self):
        shapes = [
            new_shape(ShapeType.RECTANGLE, -100, -80, 120, 80, style=Style(fill='#aabbcc')),
            new_shape(ShapeType.ELLIPSE, 40, -60, 100, 70, style=Style(fill='#3584e480')),
            new_shape(ShapeType.DIAMOND, -40, 40, 90, 90, style=Style(stroke='#e01b24')),
            new_shape(ShapeType.LINE, -150, 100, 250, -120, style=Style(stroke_width=3.0)),
        ]
        draft = new_shape(ShapeType.RECTANGLE, 0, 0, 60, 40)
        cam = Camera(x=-200, y=-150, zoom=1.0)

        for dark in (False, True):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 400, 300)
            ctx = cairo.Context(surf)
            render_scene(ctx, cam, shapes, 400, 300, dark=dark, draft_shape=draft)
            # Confirm pixels were drawn (non-empty buffer)
            self.assertGreater(sum(surf.get_data()), 0)

    def test_draw_shape_handles_zero_size(self):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 100, 100)
        ctx = cairo.Context(surf)
        draw_shape(ctx, new_shape(ShapeType.ELLIPSE, 10, 10, 0, 0))
        draw_shape(ctx, new_shape(ShapeType.RECTANGLE, 10, 10, 0, 0))
        draw_shape(ctx, new_shape(ShapeType.DIAMOND, 10, 10, 0, 0))
        draw_shape(ctx, new_shape(ShapeType.LINE, 10, 10, 0, 0))


if __name__ == '__main__':
    unittest.main()
