# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests for v2.3.0 UI refinements."""

import tempfile
import unittest
from pathlib import Path

import cairo

from chalkboard.canvas.grid import draw_grid
from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import (
    DEFAULT_PAGE_PRESET,
    PAGE_PRESETS,
    clamp_inspector_position,
    page_bounds,
)
from chalkboard.io.json import default_preferences, load_preferences, save_preferences
from chalkboard.io.svg import export_svg_string


class TestInspectorPositionClamping(unittest.TestCase):
    def test_clamps_inside_viewport_with_margins(self):
        self.assertEqual(
            clamp_inspector_position(-40, -10, 218, 300, 1200, 800, margin=14, bottom_reserve=74),
            (14, 14),
        )
        self.assertEqual(
            clamp_inspector_position(1500, 900, 218, 300, 1200, 800, margin=14, bottom_reserve=74),
            (1200 - 218 - 14, 800 - 300 - 74),
        )

    def test_handles_compact_and_unallocated_viewport(self):
        x, y = clamp_inspector_position(500, 500, 218, 300, 600, 420, margin=14, bottom_reserve=128)
        self.assertEqual(x, 600 - 218 - 14)
        self.assertEqual(y, 14)
        self.assertEqual(clamp_inspector_position(80, 90, 218, 300, 0, 0), (80, 90))


class TestPageFrameMode(unittest.TestCase):
    def test_page_mode_defaults_off_and_persists(self):
        defaults = default_preferences()
        self.assertFalse(defaults['page_mode'])
        self.assertEqual(defaults['page_preset'], DEFAULT_PAGE_PRESET)

        with tempfile.TemporaryDirectory() as tmp:
            ppath = Path(tmp) / 'prefs.json'
            save_preferences({'page_mode': True, 'page_preset': 'a4_landscape'}, path=ppath)
            loaded = load_preferences(path=ppath)
            self.assertTrue(loaded['page_mode'])
            self.assertEqual(loaded['page_preset'], 'a4_landscape')

            # Invalid preset falls back safely
            save_preferences({'page_mode': True, 'page_preset': 'bogus'}, path=ppath)
            self.assertEqual(load_preferences(path=ppath)['page_preset'], DEFAULT_PAGE_PRESET)

    def test_page_bounds_centered_and_renders_both_themes(self):
        for key, (_label, w, h) in PAGE_PRESETS.items():
            x1, y1, x2, y2 = page_bounds(key)
            self.assertAlmostEqual(x2 - x1, w)
            self.assertAlmostEqual(y2 - y1, h)
            self.assertAlmostEqual(x1 + x2, 0.0)
            self.assertAlmostEqual(y1 + y2, 0.0)

        cam = Camera()
        cam.center_on(0.0, 0.0, 1400.0, 900.0)
        for dark in (False, True):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 400, 300)
            cr = cairo.Context(surf)
            draw_grid(
                cr,
                cam,
                400,
                300,
                dark=dark,
                background_style='grid',
                show_origin_axes=True,
                page_mode=True,
                page_preset='slide_16_9',
            )
            self.assertTrue(any(b != 0 for b in bytes(surf.get_data())))


class TestThemeAndAbout(unittest.TestCase):
    def test_svg_frame_respects_dark_and_light_mode(self):
        doc = Document()
        doc.add_shape(new_shape(ShapeType.FRAME, 0, 0, 300, 200, text='Section'))
        svg_dark = export_svg_string(doc, dark=True)
        svg_light = export_svg_string(doc, dark=False)
        self.assertIn('rgba(255,255,255,0.28)', svg_dark)
        self.assertIn('#d9d9e0', svg_dark)
        self.assertIn('rgba(0,0,0,0.28)', svg_light)
        self.assertIn('#444444', svg_light)

    def test_about_dialog_links_github_repo(self):
        app_src = (Path(__file__).resolve().parent.parent / 'src' / 'chalkboard' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("about.add_link(_('GitHub Repository'), 'https://github.com/yashG0/chalkboard')", app_src)


if __name__ == '__main__':
    unittest.main()
