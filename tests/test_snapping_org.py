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

        svg = export_svg_string(Document(shapes=[frame, note]))
        self.assertIn('API', svg)
        self.assertIn('Remember tests', svg)


if __name__ == '__main__':
    unittest.main()
