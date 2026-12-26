# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from uuid import UUID

from chalkboard.core.camera import Camera
from chalkboard.core.changes import CreateShape, DeleteShape, UpdateShape
from chalkboard.core.document import Document
from chalkboard.core.fractional_index import generate_keys, key_between
from chalkboard.core.geometry import anchor_point_toward, shape_center
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.io.json import loads_document, serialize_document


class TestUUIDsAndFractionalIndexing(unittest.TestCase):
    def test_new_shape_and_document_use_uuid4(self):
        doc = Document()
        s = new_shape(ShapeType.RECTANGLE, 0, 0, 50, 50)
        self.assertEqual(UUID(doc.id).version, 4)
        self.assertEqual(UUID(s.id).version, 4)

    def test_clone_assigns_new_uuid_and_clears_z_index(self):
        orig = new_shape(ShapeType.ELLIPSE, 0, 0, 40, 40, z_index='i')
        copy = orig.clone(new_id=True)
        self.assertNotEqual(copy.id, orig.id)
        self.assertEqual(UUID(copy.id).version, 4)
        self.assertEqual(copy.z_index, '')

    def test_key_between_strictly_ordered(self):
        initial = key_between(None, None)
        before = key_between(None, initial)
        after = key_between(initial, None)
        middle = key_between(before, initial)
        self.assertLess(before, middle)
        self.assertLess(middle, initial)
        self.assertLess(initial, after)

    def test_repeated_midpoint_insertions_stay_unique_and_sorted(self):
        lo = key_between(None, None)
        hi = key_between(lo, None)
        keys = [lo, hi]
        for _ in range(100):
            mid = key_between(lo, hi)
            self.assertLess(lo, mid)
            self.assertLess(mid, hi)
            keys.append(mid)
            hi = mid
        self.assertEqual(len(keys), len(set(keys)))

    def test_generate_keys_prepend_and_append_bounds(self):
        keys = generate_keys(10)
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(keys), len(set(keys)))

        prepend = key_between(None, '01')
        self.assertLess(prepend, '01')

        append = key_between('zz', None)
        self.assertGreater(append, 'zz')

    def test_key_between_rejects_invalid_order(self):
        with self.assertRaises(ValueError):
            key_between('m', 'a')
        with self.assertRaises(ValueError):
            key_between('a', 'a')


class TestApplyChangesAndViewSeparation(unittest.TestCase):
    def test_apply_create_update_delete_and_inverse_round_trip(self):
        doc = Document()
        s = new_shape(ShapeType.RECTANGLE, 10, 20, 100, 60)

        inv_create = doc.apply([CreateShape(shape_id=s.id, data=s.to_dict())])
        self.assertIsNotNone(doc.get_shape(s.id))
        self.assertTrue(doc.get_shape(s.id).z_index)

        inv_update = doc.apply([UpdateShape(shape_id=s.id, fields={'x': 55.0, 'y': 75.0})])
        self.assertEqual((doc.get_shape(s.id).x, doc.get_shape(s.id).y), (55.0, 75.0))

        inv_delete = doc.apply([DeleteShape(shape_id=s.id)])
        self.assertIsNone(doc.get_shape(s.id))

        # Replay inverses in reverse order to restore exact original state
        doc.apply(inv_delete)
        self.assertEqual(doc.get_shape(s.id).x, 55.0)
        doc.apply(inv_update)
        self.assertEqual((doc.get_shape(s.id).x, doc.get_shape(s.id).y), (10.0, 20.0))
        doc.apply(inv_create)
        self.assertIsNone(doc.get_shape(s.id))

    def test_apply_update_moves_bound_arrow_and_delete_clears_binding(self):
        doc = Document()
        a = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 60)
        b = new_shape(ShapeType.RECTANGLE, 200, 0, 100, 60)
        arr = new_shape(ShapeType.ARROW, 0, 0, 10, 10, start_binding=a.id, end_binding=b.id)
        doc.apply([
            CreateShape(shape_id=a.id, data=a.to_dict()),
            CreateShape(shape_id=b.id, data=b.to_dict()),
            CreateShape(shape_id=arr.id, data=arr.to_dict()),
        ])
        doc.apply([UpdateShape(shape_id=b.id, fields={'x': 300.0})])
        updated_arr = doc.get_shape(arr.id)
        expected_end = anchor_point_toward(doc.get_shape(b.id), *shape_center(doc.get_shape(a.id)))
        self.assertAlmostEqual(updated_arr.x + updated_arr.width, expected_end[0], places=6)
        self.assertAlmostEqual(updated_arr.y + updated_arr.height, expected_end[1], places=6)

        doc.apply([DeleteShape(shape_id=b.id)])
        self.assertIsNone(doc.get_shape(arr.id).end_binding)

    def test_apply_rejects_unknown_field(self):
        doc = Document()
        s = new_shape(ShapeType.RECTANGLE, 0, 0, 10, 10)
        doc.add_shape(s)
        with self.assertRaises(ValueError):
            doc.apply([UpdateShape(shape_id=s.id, fields={'nonexistent': 123})])

    def test_serialize_document_excludes_camera_unless_envelope_requested(self):
        doc = Document(name='Shared')
        doc.add_shape(new_shape(ShapeType.RECTANGLE, 0, 0, 40, 40))

        shared = serialize_document(doc)
        self.assertNotIn('camera', shared)
        self.assertEqual(shared['id'], doc.id)
        self.assertTrue(shared['shapes'][0]['z_index'])

        with_view = serialize_document(doc, camera=Camera(x=10, y=20, zoom=2.0))
        self.assertEqual(with_view['camera'], {'x': 10, 'y': 20, 'zoom': 2.0})

    def test_legacy_v1_json_without_id_or_z_index_loads_cleanly(self):
        raw = (
            '{"schema_version": 1, "name": "Legacy", '
            '"shapes": ['
            '{"id": "shape-001", "type": "rectangle", "x": 0, "y": 0, "width": 50, "height": 50},'
            '{"id": "shape-002", "type": "ellipse", "x": 10, "y": 10, "width": 50, "height": 50}'
            ']}'
        )
        doc, cam = loads_document(raw)
        self.assertEqual(UUID(doc.id).version, 4)
        self.assertEqual(doc.shape_order(), ['shape-001', 'shape-002'])
        self.assertLess(doc.shapes[0].z_index, doc.shapes[1].z_index)
        self.assertEqual(cam.zoom, 1.0)


if __name__ == '__main__':
    unittest.main()
