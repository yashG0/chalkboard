# SPDX-License-Identifier: GPL-3.0-or-later
import json
import tempfile
import unittest
from pathlib import Path

from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import StrokeStyle, Style
from chalkboard.io.json import (
    SCHEMA_VERSION,
    DocumentError,
    UnsupportedSchemaError,
    clear_recovery,
    dumps_document,
    load_document,
    load_recovery,
    loads_document,
    save_document,
    save_recovery,
)


class TestDocumentPersistence(unittest.TestCase):
    def _sample_doc(self) -> tuple[Document, Camera]:
        doc = Document(name='Architecture')
        rect = new_shape(
            ShapeType.RECTANGLE,
            10,
            20,
            140,
            80,
            style=Style(stroke='#222222', fill='#ffffff', stroke_width=3.0, opacity=0.9, stroke_style=StrokeStyle.DASHED),
            shape_id='r1',
        )
        rect.rotation = 0.25
        arrow = new_shape(
            ShapeType.ARROW,
            80,
            60,
            200,
            40,
            start_binding='r1',
            start_arrow='arrow',
            end_arrow='arrow',
            shape_id='a1',
        )
        fh = new_shape(
            ShapeType.FREEHAND,
            0,
            0,
            points=[(0.0, 0.0), (10.5, 20.0), (30.0, 5.0)],
            shape_id='f1',
        )
        txt = new_shape(
            ShapeType.TEXT,
            50,
            150,
            100,
            26,
            text='Hello',
            font_size=20.0,
            shape_id='t1',
        )
        doc.shapes = [rect, arrow, fh, txt]
        cam = Camera(x=-120.0, y=45.0, zoom=1.75)
        return doc, cam

    def test_round_trip_string(self):
        doc, cam = self._sample_doc()
        loaded_doc, loaded_cam = loads_document(dumps_document(doc, cam))

        self.assertEqual(loaded_doc.name, 'Architecture')
        self.assertAlmostEqual(loaded_cam.x, -120.0)
        self.assertAlmostEqual(loaded_cam.y, 45.0)
        self.assertAlmostEqual(loaded_cam.zoom, 1.75)
        self.assertEqual(len(loaded_doc.shapes), 4)

        r = loaded_doc.get_shape('r1')
        self.assertEqual(r.style.stroke_style, StrokeStyle.DASHED)
        self.assertAlmostEqual(r.rotation, 0.25)

        a = loaded_doc.get_shape('a1')
        self.assertEqual(a.start_binding, 'r1')
        self.assertEqual(a.start_arrow, 'arrow')
        self.assertEqual(a.end_arrow, 'arrow')

        f = loaded_doc.get_shape('f1')
        self.assertEqual(f.points, [(0.0, 0.0), (10.5, 20.0), (30.0, 5.0)])

        t = loaded_doc.get_shape('t1')
        self.assertEqual(t.text, 'Hello')
        self.assertEqual(t.font_size, 20.0)

    def test_save_and_load_file_atomic(self):
        doc, cam = self._sample_doc()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'board.chalkboard.json'
            save_document(path, doc, cam)
            self.assertTrue(path.exists())
            loaded_doc, loaded_cam = load_document(path)
            self.assertEqual(loaded_doc.name, doc.name)
            self.assertEqual(len(loaded_doc.shapes), 4)
            self.assertAlmostEqual(loaded_cam.zoom, cam.zoom)

    def test_malformed_json_raises_document_error(self):
        with self.assertRaises(DocumentError):
            loads_document('{not valid json')

    def test_unsupported_schema_version_raises(self):
        payload = json.dumps({'schema_version': SCHEMA_VERSION + 99, 'shapes': []})
        with self.assertRaises(UnsupportedSchemaError):
            loads_document(payload)

    def test_missing_schema_version_raises(self):
        with self.assertRaises(DocumentError):
            loads_document(json.dumps({'name': 'No Version', 'shapes': []}))

    def test_invalid_shape_entry_raises(self):
        payload = json.dumps({'schema_version': 1, 'shapes': [{'id': 'bad', 'type': 'unknown', 'x': 0, 'y': 0}]})
        with self.assertRaises(DocumentError):
            loads_document(payload)

    def test_recovery_save_load_clear(self):
        doc, cam = self._sample_doc()
        with tempfile.TemporaryDirectory() as tmp:
            rec_path = Path(tmp) / 'recovery.chalkboard.json'
            self.assertIsNone(load_recovery(rec_path))
            save_recovery(doc, cam, rec_path)
            recovered = load_recovery(rec_path)
            self.assertIsNotNone(recovered)
            self.assertEqual(recovered[0].name, 'Architecture')
            clear_recovery(rec_path)
            self.assertIsNone(load_recovery(rec_path))


if __name__ == '__main__':
    unittest.main()
