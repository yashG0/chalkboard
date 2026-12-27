# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

import cairo

from chalkboard.canvas.renderer import render_scene
from chalkboard.core.camera import Camera
from chalkboard.core.changes import UpdateShape
from chalkboard.core.document import Document
from chalkboard.core.history import History, TransformShapesCommand, UpdateFieldsCommand
from chalkboard.core.hit_test import point_in_shape
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.snapping import (
    compute_alignment_transforms,
    compute_distribution_transforms,
    compute_snap,
)
from chalkboard.io.json import dumps_document, loads_document
from chalkboard.io.svg import export_svg_string


class TestSnappingAndAlignment(unittest.TestCase):
    def test_compute_snap_aligns_edges_and_returns_guides(self):
        target = new_shape(ShapeType.RECTANGLE, 100, 100, 80, 60)
        dx, dy, guides = compute_snap((103, 200, 183, 260), [target], threshold=6.0)
        self.assertAlmostEqual(dx, -3.0)
        self.assertAlmostEqual(dy, 0.0)
        self.assertEqual(len(guides), 1)
        self.assertEqual(guides[0].orientation, 'v')
        self.assertAlmostEqual(guides[0].position, 100.0)

    def test_align_and_distribute_transforms(self):
        a = new_shape(ShapeType.RECTANGLE, 0, 10, 40, 20)
        b = new_shape(ShapeType.RECTANGLE, 30, 50, 40, 20)
        c = new_shape(ShapeType.RECTANGLE, 200, 90, 40, 20)
        doc = Document(shapes=[a, b, c])

        before, after = compute_alignment_transforms(doc.shapes, 'left')
        TransformShapesCommand(before, after).do(doc)
        self.assertEqual(doc.get_shape(b.id).x, 0.0)
        self.assertEqual(doc.get_shape(c.id).x, 0.0)

        # Distribute horizontally across 0..240
        doc.apply([
            UpdateShape(shape_id=b.id, fields={'x': 20.0}),
            UpdateShape(shape_id=c.id, fields={'x': 200.0}),
        ])
        before_d, after_d = compute_distribution_transforms(doc.shapes, 'h')
        TransformShapesCommand(before_d, after_d).do(doc)
        self.assertAlmostEqual(doc.get_shape(b.id).x, 100.0)

    def test_locked_shapes_skipped_by_alignment(self):
        a = new_shape(ShapeType.RECTANGLE, 0, 0, 40, 20)
        b = new_shape(ShapeType.RECTANGLE, 100, 0, 40, 20, locked=True)
        before, after = compute_alignment_transforms([a, b], 'left')
        self.assertEqual(after, {})


class TestFramesNotesGroupsAndLocks(unittest.TestCase):
    def test_frame_note_group_lock_json_round_trip(self):
        frame = new_shape(ShapeType.FRAME, 0, 0, 300, 200, text='Backend', locked=True)
        note = new_shape(ShapeType.NOTE, 40, 40, 120, 100, text='TODO: cache', group_id='grp-1')
        doc = Document(shapes=[frame, note])
        loaded, _cam = loads_document(dumps_document(doc))
        self.assertTrue(loaded.get_shape(frame.id).locked)
        self.assertEqual(loaded.get_shape(frame.id).text, 'Backend')
        self.assertEqual(loaded.get_shape(note.id).group_id, 'grp-1')

    def test_frame_and_note_hit_testing(self):
        frame = new_shape(ShapeType.FRAME, 0, 0, 200, 150, text='Section')
        self.assertFalse(point_in_shape(frame, 100, 75))
        self.assertTrue(point_in_shape(frame, 20, -10))  # title area
        self.assertTrue(point_in_shape(frame, 0, 75))    # border

        note = new_shape(ShapeType.NOTE, 50, 50, 120, 100, text='Hi')
        self.assertTrue(point_in_shape(note, 110, 100))

    def test_group_and_lock_undoable_via_update_fields_command(self):
        doc = Document()
        history = History()
        a = new_shape(ShapeType.RECTANGLE, 0, 0, 40, 40)
        b = new_shape(ShapeType.ELLIPSE, 60, 0, 40, 40)
        doc.add_shape(a)
        doc.add_shape(b)

        history.execute(
            UpdateFieldsCommand(
                {a.id: {'group_id': None}, b.id: {'group_id': None}},
                {a.id: {'group_id': 'g1'}, b.id: {'group_id': 'g1'}},
            ),
            doc,
        )
        self.assertEqual(doc.get_shape(a.id).group_id, 'g1')
        history.undo(doc)
        self.assertIsNone(doc.get_shape(a.id).group_id)

    def test_render_and_svg_export_frame_note_and_guides(self):
        from chalkboard.core.snapping import SnapGuide

        frame = new_shape(ShapeType.FRAME, 10, 30, 260, 180, text='API')
        note = new_shape(ShapeType.NOTE, 40, 60, 120, 90, text='Remember tests', locked=True)
        cam = Camera(zoom=1.0)
        guides = [SnapGuide(orientation='v', position=40.0, start=0.0, end=240.0)]

        for dark in (False, True):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 240)
            ctx = cairo.Context(surf)
            render_scene(ctx, cam, [frame, note], 320, 240, dark=dark, selected_ids={note.id}, snap_guides=guides)
            self.assertGreater(sum(surf.get_data()), 0)

        import xml.etree.ElementTree as ET

        svg = export_svg_string(Document(shapes=[frame, note]))
        root = ET.fromstring(svg)
        full_text = ''.join(root.itertext())
        self.assertIn('API', full_text)
        self.assertIn('Remember tests', full_text)

    def test_align_skips_bound_arrow_and_keeps_endpoints_updated(self):
        from chalkboard.core.geometry import anchor_point_toward, shape_center
        from chalkboard.core.snapping import compute_alignment_transforms

        r1 = new_shape(ShapeType.RECTANGLE, 0.0, 0.0, 120.0, 80.0)
        r2 = new_shape(ShapeType.RECTANGLE, 240.0, 140.0, 80.0, 50.0)
        arrow = new_shape(
            ShapeType.ARROW,
            124.0,
            40.0,
            116.0,
            125.0,
            start_binding=r1.id,
            end_binding=r2.id,
        )
        doc = Document(shapes=[r1, r2, arrow])
        doc.update_bindings()

        before, after = compute_alignment_transforms(doc.shapes, 'top')
        self.assertNotIn(arrow.id, after)
        self.assertIn(r2.id, after)
        doc.apply([UpdateShape(shape_id=sid, fields=tf.to_fields()) for sid, tf in after.items()])
        doc.update_bindings(set(after.keys()))

        # Both rectangles share the top edge (y=0) and the arrow stays anchored to both borders.
        self.assertAlmostEqual(doc.get_shape(r1.id).y, 0.0)
        self.assertAlmostEqual(doc.get_shape(r2.id).y, 0.0)
        updated_arrow = doc.get_shape(arrow.id)
        from chalkboard.core.geometry import compute_connector_endpoints

        expected_start, expected_end = compute_connector_endpoints(
            doc.get_shape(r1.id),
            doc.get_shape(r2.id),
        )
        self.assertAlmostEqual(updated_arrow.x, expected_start[0], places=4)
        self.assertAlmostEqual(updated_arrow.y, expected_start[1], places=4)
        self.assertAlmostEqual(updated_arrow.x + updated_arrow.width, expected_end[0], places=4)
        self.assertAlmostEqual(updated_arrow.y + updated_arrow.height, expected_end[1], places=4)


if __name__ == '__main__':
    unittest.main()
