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

    def test_inspector_width_identical_collapsed_and_expanded(self):
        import gi

        gi.require_version('Gtk', '4.0')
        gi.require_version('Adw', '1')
        from gi.repository import Adw, Gdk, Gtk

        from chalkboard.canvas.widget import ChalkboardCanvas
        from chalkboard.hud.inspector import PropertiesInspector

        Adw.init()
        display = Gdk.Display.get_default()
        if display is not None:
            css = Gtk.CssProvider()
            css.load_from_data(
                b'.chalkboard-inspector { padding: 0; }'
                b'.chalkboard-inspector-header { padding: 5px 8px 5px 12px; min-height: 34px; }'
                b'.chalkboard-inspector-swatch { min-width: 28px; min-height: 28px; padding: 0; }'
                b'.chalkboard-seg { padding: 2px; }'
                b'.chalkboard-seg button { padding: 0 6px; min-width: 0; min-height: 26px; }'
            )
            Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        ins = PropertiesInspector(ChalkboardCanvas())
        ins.sync_from_selection(force_open=True)
        expanded_w = ins.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
        ins.set_collapsed(True)
        collapsed_w = ins.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
        ins.set_collapsed(False)
        for widgets in ins._sections.values():
            for w in widgets:
                w.set_visible(True)
        all_w = ins.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
        self.assertEqual(collapsed_w, expanded_w)
        self.assertEqual(all_w, expanded_w)

    def test_inspector_is_sticky_fixed_position(self):
        import inspect

        from chalkboard.hud.inspector import PropertiesInspector

        init_src = inspect.getsource(PropertiesInspector.__init__)
        self.assertNotIn('GestureDrag', init_src)
        self.assertNotIn('list-drag-handle-symbolic', init_src)
        self.assertIn('self.set_margin_start(14)', init_src)
        self.assertIn('self.set_margin_top(14)', init_src)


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

    def test_default_ink_inverts_symmetrically_between_light_and_dark(self):
        from chalkboard.canvas.renderer import _resolve_stroke_rgba
        from chalkboard.core.style import DEFAULT_DARK_STROKE_HEX, DEFAULT_STROKE, resolve_swatch_color
        from chalkboard.io.svg import _stroke_color

        # Dark mode maps default light ink -> light ink
        self.assertEqual(resolve_swatch_color(DEFAULT_STROKE, dark=True), DEFAULT_DARK_STROKE_HEX)
        self.assertEqual(_stroke_color(DEFAULT_STROKE, dark=True), DEFAULT_DARK_STROKE_HEX)
        # Light mode maps default dark ink -> dark ink
        self.assertEqual(resolve_swatch_color(DEFAULT_DARK_STROKE_HEX, dark=False), DEFAULT_STROKE)
        self.assertEqual(_stroke_color(DEFAULT_DARK_STROKE_HEX, dark=False), '#222222')
        self.assertEqual(
            _resolve_stroke_rgba(DEFAULT_DARK_STROKE_HEX, dark=False),
            _resolve_stroke_rgba(DEFAULT_STROKE, dark=False),
        )
        # Deliberate white stays white in light mode
        self.assertEqual(_stroke_color('#ffffff', dark=False), '#ffffff')


if __name__ == '__main__':
    unittest.main()
