# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests for v2.5.0 tldraw arrows, GPU texture cache, and What's New."""

import unittest
from pathlib import Path

from chalkboard.core.document import Document
from chalkboard.core.geometry import compute_connector_endpoints
from chalkboard.core.shape import ShapeType, new_shape


class TestTldrawArrowRouting(unittest.TestCase):
    def test_side_by_side_mismatched_heights_route_straight_horizontally(self):
        short_box = new_shape(ShapeType.RECTANGLE, 0, 20, 140, 70)
        tall_box = new_shape(ShapeType.RECTANGLE, 260, 0, 100, 280)
        (sx, sy), (ex, ey) = compute_connector_endpoints(short_box, tall_box, gap=4.0)
        self.assertAlmostEqual(sy, ey, places=4)
        self.assertAlmostEqual(sy, 55.0, places=4)
        self.assertAlmostEqual(sx, 144.0, places=4)
        self.assertAlmostEqual(ex, 256.0, places=4)

    def test_stacked_mismatched_widths_route_straight_vertically(self):
        narrow = new_shape(ShapeType.RECTANGLE, 60, 0, 100, 60)
        wide = new_shape(ShapeType.RECTANGLE, 0, 160, 260, 80)
        (sx, sy), (ex, ey) = compute_connector_endpoints(narrow, wide, gap=4.0)
        self.assertAlmostEqual(sx, ex, places=4)
        self.assertAlmostEqual(sx, 110.0, places=4)
        self.assertAlmostEqual(sy, 64.0, places=4)
        self.assertAlmostEqual(ey, 156.0, places=4)

    def test_document_update_bindings_uses_straight_connector(self):
        doc = Document()
        a = new_shape(ShapeType.RECTANGLE, 0, 20, 140, 70)
        b = new_shape(ShapeType.RECTANGLE, 260, 0, 100, 280)
        arr = new_shape(ShapeType.ARROW, 0, 0, 10, 10, start_binding=a.id, end_binding=b.id)
        doc.add_shape(a)
        doc.add_shape(b)
        doc.add_shape(arr)
        doc.update_bindings()
        got = doc.get_shape(arr.id)
        self.assertAlmostEqual(got.height, 0.0, places=4)


class TestGpuTextureCacheAndWhatsNew(unittest.TestCase):
    def test_texture_entry_caches_gdk_memory_texture(self):
        import gi

        gi.require_version('Gdk', '4.0')
        from gi.repository import Gdk

        from chalkboard.canvas.renderer import ShapeRenderCache

        cache = ShapeRenderCache()
        s = new_shape(ShapeType.RECTANGLE, 10, 10, 120, 70, text='GPU')
        tex1, ox1, oy1, w1, h1 = cache.get_texture_entry(s, zoom=1.0, device_scale=1.0)
        self.assertIsInstance(tex1, Gdk.MemoryTexture)
        self.assertGreater(w1, 120.0)
        self.assertGreater(h1, 70.0)

        tex2, ox2, oy2, _, _ = cache.get_texture_entry(s, zoom=1.15, device_scale=1.0)
        self.assertIs(tex2, tex1)
        self.assertEqual((ox1, oy1), (ox2, oy2))

        # Zooming out to 0.68x and back to 1.0x must never stretch a blurry 0.707x texture
        s2 = new_shape(ShapeType.TEXT, 10.3, 10.7, 160, 32, text='Crisp Text')
        cache.get_texture_entry(s2, zoom=0.68, device_scale=1.0)
        self.assertGreaterEqual(cache._textures[s2.id][6], 1.0)
        tex_1x, ox_1x, oy_1x, _, _ = cache.get_texture_entry(s2, zoom=1.0, device_scale=1.0)
        self.assertIsNotNone(tex_1x)
        self.assertGreaterEqual(cache._textures[s2.id][6], 1.0)
        self.assertAlmostEqual(ox_1x, round(ox_1x), places=6)
        self.assertAlmostEqual(oy_1x, round(oy_1x), places=6)

        cache.prune(set())
        self.assertEqual(cache._textures, {})

    def test_about_dialog_has_release_notes(self):
        import ast
        import xml.etree.ElementTree as ET

        app_src = (Path(__file__).resolve().parent.parent / 'src' / 'chalkboard' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("release_notes_version='2.6.7'", app_src)
        self.assertIn('release_notes=(', app_src)

        # Adw.AboutDialog only accepts p, ul, ol, li, em, code (never <b>)
        tree = ast.parse(app_src)
        release_notes_val = None
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == 'release_notes':
                        release_notes_val = ast.literal_eval(kw.value)
        self.assertIsNotNone(release_notes_val)
        root = ET.fromstring(f'<root>{release_notes_val}</root>')
        allowed = {'root', 'p', 'ul', 'ol', 'li', 'em', 'code'}
        for elem in root.iter():
            self.assertIn(elem.tag, allowed, f'Unsupported Adw.AboutDialog tag: <{elem.tag}>')

    def test_snapshot_never_opens_cairo_inside_transform_and_supports_group_drag(self):
        import inspect

        import gi

        gi.require_version('Gtk', '4.0')
        gi.require_version('Adw', '1')
        from chalkboard.canvas.widget import ChalkboardCanvas

        snap_src = inspect.getsource(ChalkboardCanvas.do_snapshot)
        self.assertIn('if tex_open:', snap_src)
        self.assertIn('snapshot.append_cairo(rect)', snap_src)
        drag_src = inspect.getsource(ChalkboardCanvas._on_drag_begin)
        self.assertIn('combined_bounds(selected)', drag_src)


if __name__ == '__main__':
    unittest.main()
