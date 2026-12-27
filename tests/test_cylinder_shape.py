# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the database (cylinder) shape and Draw default font."""

import unittest
import xml.etree.ElementTree as ET

from chalkboard.canvas.tools import Tool
from chalkboard.core.document import Document
from chalkboard.core.geometry import anchor_point_toward
from chalkboard.core.hit_test import hit_test_shapes
from chalkboard.core.interaction import shape_text_inner_rect
from chalkboard.core.rough import sketchy_cylinder_paths
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import (
    DEFAULT_FONT_FAMILY,
    Style,
    compute_inspector_sections,
)
from chalkboard.io.json import dumps_document, loads_document
from chalkboard.io.png import export_png_bytes
from chalkboard.io.svg import export_svg_string


class TestCylinderShape(unittest.TestCase):
    def test_tool_mapping_and_inspector_sections(self):
        self.assertTrue(Tool.CYLINDER.is_shape_tool)
        self.assertEqual(Tool.CYLINDER.to_shape_type(), ShapeType.CYLINDER)
        sec = compute_inspector_sections('cylinder', ['cylinder'], has_text=True)
        self.assertTrue(sec.stroke)
        self.assertTrue(sec.fill)
        self.assertTrue(sec.stroke_width)
        self.assertTrue(sec.stroke_style)
        self.assertTrue(sec.rough)
        self.assertTrue(sec.text_options)

    def test_round_trip_hit_test_anchor_and_inner_text(self):
        doc = Document()
        db = new_shape(ShapeType.CYLINDER, 100, 100, 140, 120, text='Postgres', style=Style(fill='#a5d8ff'))
        doc.add_shape(db)
        reloaded, _cam = loads_document(dumps_document(doc))
        got = reloaded.get_shape(db.id)
        self.assertEqual(got.type, ShapeType.CYLINDER)
        self.assertEqual(got.font_family, DEFAULT_FONT_FAMILY)
        self.assertEqual(DEFAULT_FONT_FAMILY, 'draw')
        self.assertIsNotNone(hit_test_shapes([got], 170, 160))
        self.assertIsNone(hit_test_shapes([got], 10, 10))

        # Side anchor hits right border; top anchor hits cap border
        rx, ry = anchor_point_toward(got, 400, 160, gap=0.0)
        self.assertAlmostEqual(rx, 240.0, delta=1.5)
        self.assertAlmostEqual(ry, 160.0, delta=1.5)
        tx, ty = anchor_point_toward(got, 170, 0, gap=0.0)
        self.assertAlmostEqual(tx, 170.0, delta=1.5)
        self.assertAlmostEqual(ty, 100.0, delta=2.0)

        # Text area shifts below the top ellipse cap
        rect_shape = new_shape(ShapeType.RECTANGLE, 100, 100, 140, 120, text='Box')
        _, cyl_ty, _, cyl_th = shape_text_inner_rect(got)
        _, rect_ty, _, rect_th = shape_text_inner_rect(rect_shape)
        self.assertGreater(cyl_ty, rect_ty)
        self.assertLess(cyl_th, rect_th)

    def test_exports_and_sketchy_paths(self):
        self.assertGreaterEqual(len(sketchy_cylinder_paths(0, 0, 120, 100, seed=7)), 4)

        doc = Document()
        db_clean = new_shape(ShapeType.CYLINDER, 0, 0, 140, 120, text='Users DB', style=Style(fill='#b2f2bb'))
        db_rough = new_shape(ShapeType.CYLINDER, 200, 0, 140, 120, text='Cache', style=Style(rough=True))
        doc.add_shape(db_clean)
        doc.add_shape(db_rough)

        svg = export_svg_string(doc, dark=True)
        ET.fromstring(svg)
        self.assertIn('Users DB', svg)
        self.assertIn('Shantell Sans Informal', svg)
        self.assertIn('<path d="M ', svg)

        png = export_png_bytes(doc, scale=2, dark=True)
        self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n'))


if __name__ == '__main__':
    unittest.main()
