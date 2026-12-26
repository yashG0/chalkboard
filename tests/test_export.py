# SPDX-License-Identifier: GPL-3.0-or-later
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from chalkboard.core.document import Document
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import StrokeStyle, Style
from chalkboard.io.png import export_png, export_png_bytes, export_png_surface
from chalkboard.io.svg import compute_export_bounds, export_svg, export_svg_string


def _png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    return struct.unpack('>II', data[16:24])


class TestExport(unittest.TestCase):
    def _sample_doc(self) -> Document:
        doc = Document(name='Export Test')
        rect = new_shape(
            ShapeType.RECTANGLE,
            10,
            20,
            100,
            60,
            style=Style(stroke='#222222', fill='#ffffff', stroke_style=StrokeStyle.DASHED),
        )
        rect.rotation = 0.2
        ellipse = new_shape(ShapeType.ELLIPSE, 140, 20, 80, 60, style=Style(fill='#3584e4'))
        diamond = new_shape(ShapeType.DIAMOND, 20, 110, 70, 70)
        arrow = new_shape(ShapeType.ARROW, 110, 145, 90, 0, start_arrow='arrow')
        fh = new_shape(ShapeType.FREEHAND, 10, 200, points=[(0, 0), (30, 20), (60, -5)])
        txt = new_shape(ShapeType.TEXT, 120, 200, 120, 24, text='A & B <tag>')
        doc.shapes = [rect, ellipse, diamond, arrow, fh, txt]
        return doc

    def test_svg_export_is_valid_xml_and_escapes_text(self):
        doc = self._sample_doc()
        svg = export_svg_string(doc, transparent=False)
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith('svg'))
        self.assertIn('A &amp; B &lt;tag&gt;', svg)
        self.assertIn('rotate(', svg)
        self.assertIn('stroke-dasharray=', svg)

    def test_svg_transparent_omits_background_rect(self):
        doc = Document(shapes=[new_shape(ShapeType.ELLIPSE, 0, 0, 50, 50)])
        opaque = export_svg_string(doc, transparent=False)
        transp = export_svg_string(doc, transparent=True)
        self.assertIn('<rect', opaque)
        self.assertNotIn('<rect', transp)

    def test_svg_file_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'board.svg'
            export_svg(path, self._sample_doc())
            self.assertTrue(path.exists())
            ET.fromstring(path.read_text(encoding='utf-8'))

    def test_png_scales_1x_2x_3x(self):
        doc = self._sample_doc()
        sizes = [_png_size(export_png_bytes(doc, scale=s)) for s in (1, 2, 3)]
        w1, h1 = sizes[0]
        self.assertEqual(sizes[1], (w1 * 2, h1 * 2))
        self.assertEqual(sizes[2], (w1 * 3, h1 * 3))

    def test_png_transparent_background_has_zero_alpha_corner(self):
        doc = Document(shapes=[new_shape(ShapeType.RECTANGLE, 50, 50, 40, 40)])
        surf = export_png_surface(doc, scale=1, transparent=True, padding=20.0)
        data = surf.get_data()
        # Top-left pixel (0, 0) in ARGB32 native endian should be all zero bytes
        self.assertEqual(bytes(data[:4]), b'\x00\x00\x00\x00')

    def test_png_file_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'board.png'
            export_png(path, self._sample_doc(), scale=2)
            self.assertTrue(path.exists())
            self.assertTrue(path.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))

    def test_empty_document_bounds(self):
        self.assertEqual(compute_export_bounds([]), (0.0, 0.0, 800.0, 600.0))


if __name__ == '__main__':
    unittest.main()
