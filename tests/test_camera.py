# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from chalkboard.core.camera import MAX_ZOOM, MIN_ZOOM, Camera
from chalkboard.core.math import clamp, compute_grid_step


class TestMathHelpers(unittest.TestCase):
    def test_clamp(self):
        self.assertEqual(clamp(-5.0, 0.0, 10.0), 0.0)
        self.assertEqual(clamp(5.0, 0.0, 10.0), 5.0)
        self.assertEqual(clamp(20.0, 0.0, 10.0), 10.0)

    def test_compute_grid_step_stays_in_band(self):
        for zoom in (0.1, 0.25, 0.5, 1.0, 2.0, 4.0, 10.0):
            minor, major = compute_grid_step(zoom)
            px = minor * zoom
            self.assertGreaterEqual(px, 16.0 - 1e-6, f'zoom={zoom}')
            self.assertLessEqual(px, 80.0 + 1e-6, f'zoom={zoom}')
            self.assertAlmostEqual(major, minor * 5.0)

    def test_compute_grid_step_rejects_non_positive_zoom(self):
        with self.assertRaises(ValueError):
            compute_grid_step(0.0)
        with self.assertRaises(ValueError):
            compute_grid_step(-1.0)


class TestCamera(unittest.TestCase):
    def test_world_screen_round_trip(self):
        cam = Camera(x=120.5, y=-45.25, zoom=2.5)
        for wx, wy in ((0.0, 0.0), (100.0, 200.0), (-50.0, 75.5)):
            sx, sy = cam.world_to_screen(wx, wy)
            rx, ry = cam.screen_to_world(sx, sy)
            self.assertAlmostEqual(rx, wx, places=9)
            self.assertAlmostEqual(ry, wy, places=9)

    def test_world_to_screen_formula(self):
        cam = Camera(x=10.0, y=20.0, zoom=2.0)
        sx, sy = cam.world_to_screen(30.0, 50.0)
        self.assertEqual((sx, sy), (40.0, 60.0))

    def test_pan_screen(self):
        cam = Camera(x=0.0, y=0.0, zoom=2.0)
        cam.pan_screen(40.0, -20.0)
        self.assertAlmostEqual(cam.x, -20.0)
        self.assertAlmostEqual(cam.y, 10.0)

    def test_zoom_at_preserves_anchor_world_point(self):
        cam = Camera(x=-50.0, y=30.0, zoom=1.0)
        cursor = (320.0, 240.0)
        before = cam.screen_to_world(*cursor)
        cam.zoom_at(*cursor, 2.5)
        after = cam.screen_to_world(*cursor)
        self.assertAlmostEqual(after[0], before[0], places=9)
        self.assertAlmostEqual(after[1], before[1], places=9)

    def test_zoom_limits_clamped(self):
        cam = Camera(zoom=0.001)
        self.assertEqual(cam.zoom, MIN_ZOOM)

        cam = Camera(zoom=999.0)
        self.assertEqual(cam.zoom, MAX_ZOOM)

        cam.zoom_at(100.0, 100.0, 0.0001)
        self.assertEqual(cam.zoom, MIN_ZOOM)

        cam.zoom_at(100.0, 100.0, 100000.0)
        self.assertEqual(cam.zoom, MAX_ZOOM)

    def test_zoom_at_rejects_non_positive_factor(self):
        cam = Camera()
        with self.assertRaises(ValueError):
            cam.zoom_at(0.0, 0.0, 0.0)
        with self.assertRaises(ValueError):
            cam.zoom_at(0.0, 0.0, -2.0)

    def test_center_on(self):
        cam = Camera(zoom=2.0)
        cam.center_on(100.0, 50.0, 800.0, 600.0)
        cx, cy = cam.world_to_screen(100.0, 50.0)
        self.assertAlmostEqual(cx, 400.0)
        self.assertAlmostEqual(cy, 300.0)

    def test_visible_world_rect(self):
        cam = Camera(x=10.0, y=20.0, zoom=2.0)
        left, top, right, bottom = cam.visible_world_rect(400.0, 200.0)
        self.assertEqual((left, top, right, bottom), (10.0, 20.0, 210.0, 120.0))

    def test_reset(self):
        cam = Camera(x=250.0, y=-120.0, zoom=3.5)
        cam.reset()
        self.assertEqual((cam.x, cam.y, cam.zoom), (0.0, 0.0, 1.0))


if __name__ == '__main__':
    unittest.main()
