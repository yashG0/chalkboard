# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from chalkboard.core.document import Document
from chalkboard.core.history import (
    AddShapesCommand,
    DeleteShapesCommand,
    History,
    ReorderShapesCommand,
    ShapeTransform,
    StyleChangeCommand,
    TransformShapesCommand,
    UpdateTextCommand,
)
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import Style


class TestHistoryCommands(unittest.TestCase):
    def test_add_and_undo_redo(self):
        doc = Document()
        history = History()
        s = new_shape(ShapeType.RECTANGLE, 10, 20, 50, 30, shape_id='r1')

        history.execute(AddShapesCommand([s]), doc)
        self.assertIsNotNone(doc.get_shape('r1'))
        self.assertTrue(history.can_undo)
        self.assertFalse(history.can_redo)

        self.assertTrue(history.undo(doc))
        self.assertIsNone(doc.get_shape('r1'))
        self.assertTrue(history.can_redo)

        self.assertTrue(history.redo(doc))
        self.assertIsNotNone(doc.get_shape('r1'))

    def test_delete_preserves_z_order_on_undo(self):
        doc = Document()
        history = History()
        s1 = new_shape(ShapeType.RECTANGLE, 0, 0, 10, 10, shape_id='s1')
        s2 = new_shape(ShapeType.ELLIPSE, 0, 0, 10, 10, shape_id='s2')
        s3 = new_shape(ShapeType.DIAMOND, 0, 0, 10, 10, shape_id='s3')
        doc.shapes = [s1, s2, s3]

        cmd = DeleteShapesCommand(doc, ['s2'])
        history.execute(cmd, doc)
        self.assertEqual(doc.shape_order(), ['s1', 's3'])

        history.undo(doc)
        self.assertEqual(doc.shape_order(), ['s1', 's2', 's3'])

    def test_transform_undo_redo_and_coalesce(self):
        doc = Document()
        history = History()
        s = new_shape(ShapeType.RECTANGLE, 0, 0, 40, 20, shape_id='s1')
        doc.add_shape(s)

        t0 = ShapeTransform.from_shape(s)
        doc.get_shape('s1').move(1, 0)
        t1 = ShapeTransform.from_shape(doc.get_shape('s1'))
        history.record(TransformShapesCommand({'s1': t0}, {'s1': t1}, coalesce_key='nudge'))

        doc.get_shape('s1').move(1, 0)
        t2 = ShapeTransform.from_shape(doc.get_shape('s1'))
        history.record(TransformShapesCommand({'s1': t1}, {'s1': t2}, coalesce_key='nudge'))

        self.assertEqual(doc.get_shape('s1').x, 2.0)
        # Both nudges coalesced into a single undo entry
        self.assertTrue(history.undo(doc))
        self.assertEqual(doc.get_shape('s1').x, 0.0)
        self.assertFalse(history.can_undo)

        self.assertTrue(history.redo(doc))
        self.assertEqual(doc.get_shape('s1').x, 2.0)

    def test_style_change_command(self):
        doc = Document()
        history = History()
        s = new_shape(ShapeType.RECTANGLE, 0, 0, 40, 20, style=Style(stroke='#000000'), shape_id='s1')
        doc.add_shape(s)

        before = {'s1': s.style.copy()}
        after = {'s1': Style(stroke='#ff0000', fill='#00ff00', stroke_width=4.0, opacity=0.5)}
        history.execute(StyleChangeCommand(before, after), doc)
        self.assertEqual(doc.get_shape('s1').style.stroke, '#ff0000')
        self.assertEqual(doc.get_shape('s1').style.fill, '#00ff00')

        history.undo(doc)
        self.assertEqual(doc.get_shape('s1').style.stroke, '#000000')
        self.assertEqual(doc.get_shape('s1').style.fill, 'transparent')

    def test_reorder_command(self):
        doc = Document()
        history = History()
        for sid in ('a', 'b', 'c'):
            doc.add_shape(new_shape(ShapeType.RECTANGLE, 0, 0, 10, 10, shape_id=sid))

        history.execute(ReorderShapesCommand(['a', 'b', 'c'], ['c', 'a', 'b']), doc)
        self.assertEqual(doc.shape_order(), ['c', 'a', 'b'])

        history.undo(doc)
        self.assertEqual(doc.shape_order(), ['a', 'b', 'c'])

    def test_new_command_clears_redo_stack(self):
        doc = Document()
        history = History()
        s1 = new_shape(ShapeType.RECTANGLE, 0, 0, 10, 10, shape_id='s1')
        s2 = new_shape(ShapeType.RECTANGLE, 20, 20, 10, 10, shape_id='s2')
        history.execute(AddShapesCommand([s1]), doc)
        history.undo(doc)
        self.assertTrue(history.can_redo)

        history.execute(AddShapesCommand([s2]), doc)
        self.assertFalse(history.can_redo)

    def test_max_depth_caps_undo_stack(self):
        doc = Document()
        history = History(max_depth=2)
        for i in range(4):
            history.execute(AddShapesCommand([new_shape(ShapeType.RECTANGLE, i, 0, 10, 10, shape_id=f's{i}')]), doc)
        self.assertTrue(history.undo(doc))
        self.assertTrue(history.undo(doc))
        self.assertFalse(history.undo(doc))

    def test_shape_clone_creates_independent_copy(self):
        orig = new_shape(ShapeType.ELLIPSE, 10, 20, 30, 40, style=Style(fill='#123456'), shape_id='orig')
        cloned = orig.clone(dx=15, dy=-5, new_id=True)
        self.assertNotEqual(cloned.id, orig.id)
        self.assertEqual((cloned.x, cloned.y), (25, 15))
        cloned.style.fill = '#abcdef'
        self.assertEqual(orig.style.fill, '#123456')

    def test_style_change_coalescing(self):
        doc = Document()
        history = History()
        s = new_shape(ShapeType.RECTANGLE, 0, 0, 40, 20, style=Style(stroke_width=2.0), shape_id='s1')
        doc.add_shape(s)

        s0 = s.style.copy()
        s1 = Style(stroke_width=4.0)
        s2 = Style(stroke_width=8.0)
        history.execute(StyleChangeCommand({'s1': s0}, {'s1': s1}, coalesce_key='stroke_width'), doc)
        history.execute(StyleChangeCommand({'s1': s1}, {'s1': s2}, coalesce_key='stroke_width'), doc)
        self.assertEqual(doc.get_shape('s1').style.stroke_width, 8.0)
        self.assertTrue(history.undo(doc))
        self.assertEqual(doc.get_shape('s1').style.stroke_width, 2.0)
        self.assertFalse(history.can_undo)

    def test_update_text_command_undo_redo(self):
        doc = Document()
        history = History()
        t = new_shape(ShapeType.TEXT, 10, 10, 60, 24, text='Old', shape_id='t1')
        doc.add_shape(t)

        history.execute(UpdateTextCommand('t1', ('Old', 60, 24), ('Updated', 90, 24)), doc)
        self.assertEqual((doc.get_shape('t1').text, doc.get_shape('t1').width), ('Updated', 90))
        history.undo(doc)
        self.assertEqual((doc.get_shape('t1').text, doc.get_shape('t1').width), ('Old', 60))
        history.redo(doc)
        self.assertEqual((doc.get_shape('t1').text, doc.get_shape('t1').width), ('Updated', 90))


if __name__ == '__main__':
    unittest.main()
