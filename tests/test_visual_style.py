# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

import cairo

from chalkboard.canvas.renderer import render_scene
from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.rough import (
    sketchy_diamond_paths,
    sketchy_ellipse_paths,
    sketchy_line_paths,
    sketchy_rect_paths,
)
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import FILL_PALETTE, STROKE_PALETTE, Style, parse_hex_color
from chalkboard.io.json import dumps_document, loads_document


class TestVisualStyleAndRough(unittest.TestCase):
    def test_palettes_parse_cleanly(self):
        for color, _name in STROKE_PALETTE:
            self.assertIsNotNone(parse_hex_color(color))
        for color, _name in FILL_PALETTE:
            parse_hex_color(color)  # transparent returns None, hex returns tuple

    def test_rough_paths_are_deterministic_for_same_seed(self):
        a = sketchy_rect_paths(10, 20, 120, 80, seed=42)
        b = sketchy_rect_paths(10, 20, 120, 80, seed=42)
        c = sketchy_rect_paths(10, 20, 120, 80, seed=99)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(len(sketchy_line_paths(0, 0, 100, 0, seed=7)), 1)
        self.assertEqual(len(sketchy_diamond_paths(0, 0, 100, 100, seed=7)), 4)
        self.assertEqual(len(sketchy_ellipse_paths(50, 50, 40, 30, seed=7)), 1)

    def test_rough_and_seed_round_trip_json(self):
        s = new_shape(ShapeType.RECTANGLE, 0, 0, 80, 60, style=Style(rough=True), seed=12345)
        doc = Document(shapes=[s])
        loaded, _cam = loads_document(dumps_document(doc))
        ls = loaded.get_shape(s.id)
        self.assertTrue(ls.style.rough)
        self.assertEqual(ls.seed, 12345)

    def test_render_all_rough_shapes_light_and_dark(self):
        rough_style = Style(stroke='#3584e4', fill='#99c1f1', stroke_width=2.0, rough=True)
        shapes = [
            new_shape(ShapeType.RECTANGLE, 20, 20, 100, 60, style=rough_style, seed=1),
            new_shape(ShapeType.ELLIPSE, 150, 20, 100, 60, style=rough_style, seed=2),
            new_shape(ShapeType.DIAMOND, 20, 110, 90, 90, style=rough_style, seed=3),
            new_shape(ShapeType.ARROW, 140, 155, 110, 0, style=Style(rough=True), seed=4),
        ]
        cam = Camera(zoom=1.0)
        for dark in (False, True):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 240)
            ctx = cairo.Context(surf)
            render_scene(ctx, cam, shapes, 320, 240, dark=dark)
            self.assertGreater(sum(surf.get_data()), 0)


if __name__ == '__main__':
    unittest.main()
