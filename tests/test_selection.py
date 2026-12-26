# SPDX-License-Identifier: GPL-3.0-or-later
import math
import unittest

import cairo

from chalkboard.canvas.renderer import render_scene
from chalkboard.core.camera import Camera
from chalkboard.core.geometry import (
    apply_resize_to_bounds,
    combined_bounds,
    distance_to_segment,
    normalize_rect,
    rotate_point,
    set_shape_bounds,
    shape_center,
)
from chalkboard.core.hit_test import (
    ROTATE_HANDLE,
    hit_test_handle,
    hit_test_shapes,
    point_in_shape,
    selection_handles,
    shapes_in_marquee,
)
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import Style


class TestGeometry(unittest.TestCase):
    def test_rotate_point_90_deg(self):
        rx, ry = rotate_point(10.0, 0.0, 0.0, 0.0, math.pi / 2.0)
        self.assertAlmostEqual(rx, 0.0, places=9)
        self.assertAlmostEqual(ry, 10.0, places=9)

    def test_distance_to_segment(self):
        self.assertAlmostEqual(distance_to_segment(5.0, 3.0, 0.0, 0.0, 10.0, 0.0), 3.0)
        self.assertAlmostEqual(distance_to_segment(-3.0, 4.0, 0.0, 0.0, 10.0, 0.0), 5.0)

    def test_normalize_rect(self):
        self.assertEqual(normalize_rect(50, 40, 10, 20), (10, 20, 50, 40))

    def test_combined_bounds(self):
        a = new_shape(ShapeType.RECTANGLE, 10, 20, 30, 40)
        b = new_shape(ShapeType.ELLIPSE, -5, 50, 20, 30)
        self.assertEqual(combined_bounds([a, b]), (-5, 20, 40, 80))
        self.assertIsNone(combined_bounds([]))

    def test_apply_resize_and_min_size(self):
        b = (10.0, 20.0, 110.0, 80.0)
        self.assertEqual(apply_resize_to_bounds(b, 'se', 20.0, -10.0), (10.0, 20.0, 130.0, 70.0))
        self.assertEqual(apply_resize_to_bounds(b, 'nw', 500.0, 500.0, min_size=10.0), (100.0, 70.0, 110.0, 80.0))

    def test_set_shape_bounds_preserves_line_direction(self):
        line = new_shape(ShapeType.LINE, 100.0, 80.0, -60.0, -40.0)
        set_shape_bounds(line, (20.0, 10.0, 120.0, 90.0))
        self.assertEqual((line.x, line.y, line.width, line.height), (120.0, 90.0, -100.0, -80.0))


class TestHitTesting(unittest.TestCase):
    def test_hit_test_rectangle_filled_and_unfilled(self):
        unfilled = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 100)
        self.assertTrue(point_in_shape(unfilled, 50, 50))
        self.assertTrue(point_in_shape(unfilled, 0, 50))
        self.assertFalse(point_in_shape(unfilled, 150, 50))

        filled = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 100, style=Style(fill='#ffffff'))
        self.assertTrue(point_in_shape(filled, 50, 50))

    def test_hit_test_unfilled_ellipse_and_diamond_interior(self):
        unfilled_ellipse = new_shape(ShapeType.ELLIPSE, 0, 0, 100, 60)
        self.assertTrue(point_in_shape(unfilled_ellipse, 50, 30))
        self.assertTrue(point_in_shape(unfilled_ellipse, 0, 30))
        self.assertFalse(point_in_shape(unfilled_ellipse, 2, 2))

        unfilled_diamond = new_shape(ShapeType.DIAMOND, 0, 0, 100, 100)
        self.assertTrue(point_in_shape(unfilled_diamond, 50, 50))
        self.assertTrue(point_in_shape(unfilled_diamond, 50, 0))
        self.assertFalse(point_in_shape(unfilled_diamond, 5, 5))

    def test_task1_regression_create_select_drag_and_handle_priority(self):
        from chalkboard.canvas.tools import Tool
        from chalkboard.core.document import Document
        from chalkboard.core.history import (
            AddShapesCommand,
            History,
            ShapeTransform,
            TransformShapesCommand,
        )

        # Simulate creating an unfilled rectangle, ellipse, and diamond
        for stype in (ShapeType.RECTANGLE, ShapeType.ELLIPSE, ShapeType.DIAMOND):
            doc = Document()
            history = History()
            shape = new_shape(stype, 100.0, 100.0, 200.0, 120.0)
            history.execute(AddShapesCommand([shape]), doc)

            # Default tool after non-freehand draw (unlocked) is SELECT
            self.assertFalse(Tool.SELECT.is_shape_tool)
            created = doc.get_shape(shape.id)
            self.assertEqual(created.style.fill, 'transparent')

            # Dragging in the exact center must hit the unfilled shape
            cx, cy = shape_center(created)
            hit = hit_test_shapes(doc.shapes, cx, cy, tolerance=8.0)
            self.assertIsNotNone(hit)
            self.assertEqual(hit.id, shape.id)

            # Resize and rotate handles must still be detectable above bounds
            bounds = created.normalized_bounds()
            self.assertEqual(hit_test_handle(bounds, bounds[2], bounds[3], zoom=1.0), 'se')
            handles = selection_handles(bounds, zoom=1.0)
            rx, ry = handles[ROTATE_HANDLE]
            self.assertEqual(hit_test_handle(bounds, rx, ry, zoom=1.0), ROTATE_HANDLE)

            # One drag (single TransformShapesCommand) = one undo step back to origin
            before = {shape.id: ShapeTransform.from_shape(created)}
            after = {shape.id: ShapeTransform(180.0, 150.0, 200.0, 120.0, 0.0)}
            history.execute(TransformShapesCommand(before, after), doc)
            self.assertEqual((doc.get_shape(shape.id).x, doc.get_shape(shape.id).y), (180.0, 150.0))

            history.undo(doc)
            self.assertEqual((doc.get_shape(shape.id).x, doc.get_shape(shape.id).y), (100.0, 100.0))
            history.undo(doc)
            self.assertIsNone(doc.get_shape(shape.id))

    def test_hit_test_ellipse(self):
        filled = new_shape(ShapeType.ELLIPSE, 0, 0, 100, 60, style=Style(fill='#3584e4'))
        self.assertTrue(point_in_shape(filled, 50, 30))
        self.assertFalse(point_in_shape(filled, 2, 2))

    def test_hit_test_diamond(self):
        filled = new_shape(ShapeType.DIAMOND, 0, 0, 100, 100, style=Style(fill='#f9f06b'))
        self.assertTrue(point_in_shape(filled, 50, 50))
        self.assertFalse(point_in_shape(filled, 5, 5))

    def test_hit_test_line(self):
        line = new_shape(ShapeType.LINE, 0, 0, 100, 0)
        self.assertTrue(point_in_shape(line, 50, 3))
        self.assertFalse(point_in_shape(line, 50, 25))

    def test_hit_test_rotated_shape(self):
        rect = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 20, style=Style(fill='#ffffff'))
        rect.rotation = math.pi / 2.0
        cx, cy = shape_center(rect)
        # Along vertical axis after 90-deg rotation
        self.assertTrue(point_in_shape(rect, cx, cy + 40))
        # Outside along old horizontal axis
        self.assertFalse(point_in_shape(rect, cx + 40, cy))

    def test_topmost_shape_wins(self):
        bottom = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 100, style=Style(fill='#fff'), shape_id='bottom')
        top = new_shape(ShapeType.RECTANGLE, 20, 20, 100, 100, style=Style(fill='#eee'), shape_id='top')
        hit = hit_test_shapes([bottom, top], 50, 50)
        self.assertIs(hit, top)

    def test_shapes_in_marquee(self):
        a = new_shape(ShapeType.RECTANGLE, 0, 0, 20, 20, shape_id='a')
        b = new_shape(ShapeType.RECTANGLE, 200, 200, 20, 20, shape_id='b')
        hits = shapes_in_marquee([a, b], (-10, -10, 50, 50))
        self.assertEqual([s.id for s in hits], ['a'])

    def test_selection_handles_and_hit_test(self):
        bounds = (0.0, 0.0, 100.0, 60.0)
        handles = selection_handles(bounds, zoom=1.0)
        self.assertEqual(handles['se'], (100.0, 60.0))
        self.assertEqual(hit_test_handle(bounds, 100.0, 60.0, zoom=1.0), 'se')
        rx, ry = handles[ROTATE_HANDLE]
        self.assertEqual(hit_test_handle(bounds, rx, ry, zoom=1.0), ROTATE_HANDLE)
        self.assertIsNone(hit_test_handle(bounds, 50.0, 30.0, zoom=1.0))


class TestSelectionRendering(unittest.TestCase):
    def test_render_single_multi_and_marquee(self):
        s1 = new_shape(ShapeType.RECTANGLE, 20, 20, 80, 60, style=Style(fill='#ccddee'), shape_id='s1')
        s1.rotation = 0.3
        s2 = new_shape(ShapeType.ELLIPSE, 150, 60, 90, 70, shape_id='s2')
        cam = Camera(zoom=1.0)

        for sel, marquee in (({'s1'}, None), ({'s1', 's2'}, None), (set(), (10, 10, 200, 150))):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 240)
            ctx = cairo.Context(surf)
            render_scene(ctx, cam, [s1, s2], 320, 240, selected_ids=sel, marquee_rect=marquee)
            self.assertGreater(sum(surf.get_data()), 0)


if __name__ == '__main__':
    unittest.main()
