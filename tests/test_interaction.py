# SPDX-License-Identifier: GPL-3.0-or-later
import math
import unittest

import cairo

from chalkboard.canvas.renderer import ShapeRenderCache, render_scene
from chalkboard.core.camera import Camera
from chalkboard.core.interaction import (
    constrain_angle_delta,
    constrain_box_delta,
    ease_out_cubic,
    edge_autoscroll_velocity,
    fit_camera_to_shapes,
)
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import Style


class TestInteractionHelpers(unittest.TestCase):
    def test_constrain_box_delta_preserves_quadrant(self):
        self.assertEqual(constrain_box_delta(80.0, 30.0), (80.0, 80.0))
        self.assertEqual(constrain_box_delta(-40.0, 90.0), (-90.0, 90.0))
        self.assertEqual(constrain_box_delta(-50.0, -20.0), (-50.0, -50.0))

    def test_constrain_angle_delta_snaps_to_45_degrees(self):
        dx, dy = constrain_angle_delta(100.0, 10.0)
        self.assertAlmostEqual(dy, 0.0, places=5)
        self.assertAlmostEqual(dx, math.hypot(100.0, 10.0), places=5)

        dx2, dy2 = constrain_angle_delta(100.0, 95.0)
        self.assertAlmostEqual(dx2, dy2, places=5)

    def test_fit_camera_to_shapes_centers_and_clamps(self):
        a = new_shape(ShapeType.RECTANGLE, 100, 100, 200, 100)
        b = new_shape(ShapeType.RECTANGLE, 500, 300, 200, 100)
        cam = fit_camera_to_shapes([a, b], 800, 600)
        self.assertIsNotNone(cam)
        cx, cy = cam.world_to_screen(400.0, 250.0)
        self.assertAlmostEqual(cx, 400.0, places=6)
        self.assertAlmostEqual(cy, 300.0, places=6)
        self.assertIsNone(fit_camera_to_shapes([], 800, 600))

    def test_ease_out_cubic_bounds(self):
        self.assertEqual(ease_out_cubic(0.0), 0.0)
        self.assertEqual(ease_out_cubic(1.0), 1.0)
        self.assertGreater(ease_out_cubic(0.5), 0.5)

    def test_edge_autoscroll_velocity(self):
        self.assertEqual(edge_autoscroll_velocity(400, 300, 800, 600), (0.0, 0.0))
        vx, vy = edge_autoscroll_velocity(10, 590, 800, 600, margin=40, max_speed=16)
        self.assertGreater(vx, 0.0)
        self.assertLess(vy, 0.0)


class TestShapeRenderCache(unittest.TestCase):
    def test_cache_renders_invalidates_and_prunes(self):
        cache = ShapeRenderCache()
        s = new_shape(ShapeType.RECTANGLE, 20, 20, 80, 60, style=Style(fill='#3584e4'))
        cam = Camera(zoom=1.0)

        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 200)
        ctx = cairo.Context(surf)
        render_scene(ctx, cam, [s], 200, 200, render_cache=cache)
        self.assertGreater(sum(surf.get_data()), 0)
        self.assertIn(s.id, cache._entries)

        # Updating color refreshes cache key cleanly
        first_key = cache._entries[s.id][0]
        s.style.fill = '#e01b24'
        render_scene(ctx, cam, [s], 200, 200, render_cache=cache)
        self.assertNotEqual(cache._entries[s.id][0], first_key)

        cache.prune(set())
        self.assertEqual(len(cache._entries), 0)


if __name__ == '__main__':
    unittest.main()
