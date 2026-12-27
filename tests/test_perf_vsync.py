# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests for VSync frame-clock animations and render caching."""

import inspect
import unittest


class _FakeClock:
    def __init__(self, frame_time_us: int):
        self._t = frame_time_us

    def get_frame_time(self) -> int:
        return self._t


class TestVSyncAnimations(unittest.TestCase):
    def test_canvas_uses_tick_callback_instead_of_timeout_add(self):
        import gi

        gi.require_version('Gtk', '4.0')
        gi.require_version('Adw', '1')
        from chalkboard.canvas.widget import ChalkboardCanvas

        anim_src = inspect.getsource(ChalkboardCanvas._animate_camera_to)
        auto_src = inspect.getsource(ChalkboardCanvas._start_autoscroll)
        self.assertIn('add_tick_callback', anim_src)
        self.assertNotIn('timeout_add', anim_src)
        self.assertIn('add_tick_callback', auto_src)
        self.assertNotIn('timeout_add', auto_src)

    def test_camera_animation_advances_from_frame_clock(self):
        import gi

        gi.require_version('Gtk', '4.0')
        gi.require_version('Adw', '1')
        from chalkboard.canvas.widget import CAMERA_ANIM_DURATION_S, ChalkboardCanvas

        canvas = ChalkboardCanvas()
        canvas._anim_from = (0.0, 0.0, 1.0)
        canvas._anim_to = (100.0, 50.0, 2.0)
        canvas._anim_start_us = None

        keep = canvas._tick_camera_animation(canvas, _FakeClock(1_000_000))
        self.assertTrue(keep)
        self.assertAlmostEqual(canvas.camera.x, 0.0, places=4)

        half_us = 1_000_000 + int(CAMERA_ANIM_DURATION_S * 500_000)
        keep_mid = canvas._tick_camera_animation(canvas, _FakeClock(half_us))
        self.assertTrue(keep_mid)
        self.assertGreater(canvas.camera.x, 50.0)  # ease_out_cubic accelerates early

        end_us = 1_000_000 + int(CAMERA_ANIM_DURATION_S * 1_000_000) + 10_000
        keep_end = canvas._tick_camera_animation(canvas, _FakeClock(end_us))
        self.assertFalse(keep_end)
        self.assertAlmostEqual(canvas.camera.x, 100.0, places=4)
        self.assertAlmostEqual(canvas.camera.y, 50.0, places=4)
        self.assertAlmostEqual(canvas.camera.zoom, 2.0, places=4)

    def test_autoscroll_velocity_scales_with_frame_delta(self):
        import gi

        gi.require_version('Gtk', '4.0')
        gi.require_version('Adw', '1')
        from chalkboard.canvas.widget import ChalkboardCanvas

        canvas = ChalkboardCanvas()
        canvas._interaction = 'move'
        canvas._pointer_x = 1275.0
        canvas._pointer_y = 360.0
        canvas.get_width = lambda: 1280
        canvas.get_height = lambda: 720
        canvas._apply_drag_at_screen = lambda _x, _y: None
        canvas.camera.x = 0.0
        canvas.camera.y = 0.0
        canvas.camera.zoom = 1.0

        # Frame 1 establishes baseline timestamp (dt_scale = 1.0 -> 1/60s step)
        canvas._autoscroll_last_us = None
        canvas._tick_autoscroll(canvas, _FakeClock(0))
        step_60 = canvas.camera.x

        # Next frame after 8.333ms (120 Hz) should move ~half as far per frame
        canvas.camera.x = 0.0
        canvas._tick_autoscroll(canvas, _FakeClock(8_333))
        step_120 = canvas.camera.x

        self.assertGreater(step_60, 0.0)
        self.assertAlmostEqual(step_120, step_60 * 0.5, delta=0.05)


if __name__ == '__main__':
    unittest.main()
