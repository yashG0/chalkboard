# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests for v2.6.0 memory, LRU, rebuild budget, async autosave, and spatial grid."""

import unittest

from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.spatial import SpatialGrid


class TestShapeCacheMemoryAndBudget(unittest.TestCase):
    def test_gpu_upload_releases_duplicate_image_surface(self):
        from chalkboard.canvas.renderer import ShapeRenderCache

        cache = ShapeRenderCache(max_bytes=64 * 1024 * 1024)
        s = new_shape(ShapeType.RECTANGLE, 0, 0, 120, 70, text='Mem')
        tex, _ox, _oy, _w, _h = cache.get_texture_entry(s, zoom=1.0)
        self.assertIsNotNone(tex)
        self.assertEqual(len(cache._entries), 0)
        self.assertEqual(len(cache._textures), 1)
        self.assertGreater(cache.total_bytes, 0)

    def test_byte_budget_lru_evicts_oldest(self):
        from chalkboard.canvas.renderer import ShapeRenderCache

        # Small budget holds roughly 2 shapes, forcing LRU eviction on the 3rd
        cache = ShapeRenderCache(max_bytes=95_000)
        s1 = new_shape(ShapeType.RECTANGLE, 0, 0, 120, 70)
        s2 = new_shape(ShapeType.RECTANGLE, 200, 0, 120, 70)
        s3 = new_shape(ShapeType.RECTANGLE, 400, 0, 120, 70)
        cache.get_texture_entry(s1, zoom=1.0)
        cache.get_texture_entry(s2, zoom=1.0)
        # Touch s1 so s2 becomes least recently used
        cache.get_texture_entry(s1, zoom=1.0)
        cache.get_texture_entry(s3, zoom=1.0)
        self.assertIn(s1.id, cache._textures)
        self.assertNotIn(s2.id, cache._textures)
        self.assertIn(s3.id, cache._textures)
        self.assertLessEqual(cache.total_bytes, 95_000)

    def test_per_frame_zoom_rebuild_budget_defers_excess(self):
        from chalkboard.canvas.renderer import ShapeRenderCache

        cache = ShapeRenderCache(max_bytes=64 * 1024 * 1024)
        shapes = [new_shape(ShapeType.RECTANGLE, i * 150, 0, 100, 60) for i in range(10)]
        for s in shapes:
            cache.get_texture_entry(s, zoom=1.0)

        cache.begin_frame(rebuild_budget=3)
        for s in shapes:
            cache.get_texture_entry(s, zoom=2.0)
        self.assertEqual(cache._frame_rebuilds, 3)
        self.assertTrue(cache.needs_more_frames)


class TestSpatialGrid(unittest.TestCase):
    def test_matches_linear_culling_including_negative_and_oversized(self):
        shapes = [
            new_shape(ShapeType.RECTANGLE, -400, -300, 100, 80),
            new_shape(ShapeType.ELLIPSE, 50, 40, 120, 90),
            new_shape(ShapeType.CYLINDER, 900, 700, 120, 100),
            new_shape(ShapeType.FRAME, -2000, -2000, 5000, 5000),  # oversized
        ]
        grid = SpatialGrid(cell_size=256.0)
        grid.ensure_indexed(shapes)

        rect = (-50, -50, 300, 300)
        expected = [i for i, s in enumerate(shapes) if s.intersects_rect(rect)]
        got = [i for i in grid.query_indices(rect) if shapes[i].intersects_rect(rect)]
        self.assertEqual(got, expected)

        # Point query hits ellipse + oversized frame
        pt_hits = [i for i in grid.query_point_indices(100, 80, tolerance=4.0) if shapes[i].intersects_rect((96, 76, 104, 84))]
        self.assertEqual(pt_hits, [1, 3])


class TestBackgroundAutosaveSafety(unittest.TestCase):
    def test_window_uses_background_thread_with_generation_guard(self):
        from pathlib import Path

        src = (Path(__file__).resolve().parent.parent / 'src' / 'chalkboard' / 'window.py').read_text(encoding='utf-8')
        self.assertIn('threading.Thread', src)
        self.assertIn('self._recovery_gen', src)
        self.assertIn('self._recovery_lock', src)


if __name__ == '__main__':
    unittest.main()
