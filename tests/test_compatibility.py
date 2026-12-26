# SPDX-License-Identifier: GPL-3.0-or-later
"""Backward-compatibility tests across every 1.x board format."""

import io
import json
import tempfile
import unittest
from pathlib import Path

import cairo

from chalkboard.io.container import asset_hash, load_board, save_chalk
from chalkboard.io.json import loads_document


class TestHistoricalFormatCompatibility(unittest.TestCase):
    def test_v1_0_minimal_json(self):
        raw = json.dumps({
            'schema_version': 1,
            'name': 'Old 1.0 Board',
            'camera': {'x': 0, 'y': 0, 'zoom': 1.0},
            'shapes': [
                {
                    'id': 'shape-001',
                    'type': 'rectangle',
                    'x': 100,
                    'y': 100,
                    'width': 200,
                    'height': 120,
                    'style': {'stroke': '#222222', 'fill': '#ffffff', 'stroke_width': 2},
                }
            ],
        })
        doc, cam = loads_document(raw)
        self.assertEqual(doc.name, 'Old 1.0 Board')
        self.assertEqual(cam.zoom, 1.0)
        s = doc.get_shape('shape-001')
        self.assertIsNotNone(s)
        self.assertTrue(s.z_index)
        self.assertEqual(s.curve_offset, 0.0)
        self.assertFalse(s.style.rough)
        self.assertFalse(s.locked)
        self.assertIsNone(s.group_id)
        self.assertIsNone(s.asset_id)

    def test_v1_2_to_v1_6_features_in_single_archive(self):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8)
        cr = cairo.Context(surf)
        cr.set_source_rgb(0.9, 0.2, 0.2)
        cr.paint()
        buf = io.BytesIO()
        surf.write_to_png(buf)
        png = buf.getvalue()
        aid = asset_hash(png)

        raw = json.dumps({
            'schema_version': 1,
            'id': '11111111-1111-4111-8111-111111111111',
            'name': 'Full 1.x',
            'shapes': [
                {'id': 'f1', 'type': 'frame', 'x': 0, 'y': 0, 'width': 400, 'height': 300, 'text': 'Section', 'z_index': 'a'},
                {'id': 'n1', 'type': 'note', 'x': 20, 'y': 20, 'width': 120, 'height': 90, 'text': 'Hi', 'group_id': 'g1', 'locked': True, 'z_index': 'b'},
                {'id': 'a1', 'type': 'arrow', 'x': 140, 'y': 60, 'width': 120, 'height': 0, 'curve_offset': 35.0, 'text': 'flow', 'z_index': 'c'},
                {'id': 'p1', 'type': 'freehand', 'x': 10, 'y': 150, 'points': [[0, 0], [30, 10]], 'pressures': [0.2, 0.9], 'z_index': 'd'},
                {'id': 'h1', 'type': 'freehand', 'x': 10, 'y': 180, 'points': [[0, 0], [40, 0]], 'is_highlighter': True, 'z_index': 'e'},
                {'id': 'r1', 'type': 'rectangle', 'x': 200, 'y': 120, 'width': 90, 'height': 60, 'seed': 777, 'style': {'rough': True}, 'z_index': 'f'},
                {'id': 'i1', 'type': 'image', 'x': 260, 'y': 20, 'width': 64, 'height': 64, 'asset_id': aid, 'z_index': 'g'},
            ],
        })
        doc, cam = loads_document(raw)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'full.chalk'
            save_chalk(path, doc, cam, {aid: png})
            ld, _lc, assets = load_board(path)
            self.assertEqual(len(ld.shapes), 7)
            self.assertEqual(ld.get_shape('f1').text, 'Section')
            self.assertTrue(ld.get_shape('n1').locked)
            self.assertEqual(ld.get_shape('n1').group_id, 'g1')
            self.assertEqual(ld.get_shape('a1').curve_offset, 35.0)
            self.assertEqual(ld.get_shape('p1').pressures, [0.2, 0.9])
            self.assertTrue(ld.get_shape('h1').is_highlighter)
            self.assertTrue(ld.get_shape('r1').style.rough)
            self.assertEqual(ld.get_shape('r1').seed, 777)
            self.assertEqual(assets[aid], png)


if __name__ == '__main__':
    unittest.main()
