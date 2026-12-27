# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for tldraw-style text options (font, size, alignment) and persistence."""

import json
import unittest
import xml.etree.ElementTree as ET

from chalkboard.canvas.renderer import (
    measure_shape_text_height,
    wrap_text_lines_pango,
)
from chalkboard.core.document import Document
from chalkboard.core.shape import Shape, ShapeType, new_shape
from chalkboard.core.style import (
    DEFAULT_FONT_FAMILY,
    DEFAULT_FONT_SIZE,
    TEXT_SIZE_PRESETS,
    compute_active_choice,
    compute_inspector_sections,
    effective_text_align,
    match_size_preset,
)
from chalkboard.io.json import dumps_document, loads_document
from chalkboard.io.png import export_png_bytes
from chalkboard.io.svg import export_svg_string


class TestTextOptionsCore(unittest.TestCase):
    def test_size_preset_M_matches_default_shape_font_size(self):
        preset_map = dict(TEXT_SIZE_PRESETS)
        self.assertEqual(preset_map['M'], DEFAULT_FONT_SIZE)
        self.assertEqual(Shape(id='a', type=ShapeType.RECTANGLE, x=0, y=0).font_size, preset_map['M'])
        self.assertEqual(match_size_preset(18.0), 'M')
        self.assertEqual(match_size_preset(14.0), 'S')
        self.assertEqual(match_size_preset(24.0), 'L')
        self.assertEqual(match_size_preset(32.0), 'XL')
        self.assertIsNone(match_size_preset(21.5))

    def test_old_file_custom_font_size_and_defaults_preserved(self):
        legacy_json = json.dumps({
            'schema_version': 1,
            'id': 'doc-1',
            'name': 'Legacy',
            'shapes': [
                {
                    'id': 't1',
                    'type': 'text',
                    'x': 10,
                    'y': 20,
                    'width': 100,
                    'height': 30,
                    'text': 'Hello',
                    'font_size': 21.5,
                },
                {
                    'id': 'r1',
                    'type': 'rectangle',
                    'x': 0,
                    'y': 0,
                    'width': 140,
                    'height': 70,
                    'text': 'Box',
                },
            ],
        })
        doc, _cam = loads_document(legacy_json)
        t1 = doc.get_shape('t1')
        r1 = doc.get_shape('r1')
        self.assertEqual(t1.font_size, 21.5)
        self.assertEqual(t1.font_family, DEFAULT_FONT_FAMILY)
        self.assertIsNone(t1.text_align)
        self.assertEqual(effective_text_align(t1.type.value, t1.text_align), 'left')
        self.assertEqual(effective_text_align(r1.type.value, r1.text_align), 'center')
        self.assertIsNone(match_size_preset(t1.font_size))

    def test_save_and_reopen_text_options_round_trip(self):
        doc = Document()
        s = new_shape(
            ShapeType.RECTANGLE,
            0,
            0,
            160,
            80,
            text='Styled Box',
            font_family='mono',
            font_size=24.0,
            text_align='right',
        )
        doc.add_shape(s)
        reloaded, _cam = loads_document(dumps_document(doc))
        got = reloaded.get_shape(s.id)
        self.assertEqual(got.font_family, 'mono')
        self.assertEqual(got.font_size, 24.0)
        self.assertEqual(got.text_align, 'right')

    def test_inspector_text_options_visibility_and_mixed_state(self):
        self.assertTrue(compute_inspector_sections('text', []).text_options)
        self.assertFalse(compute_inspector_sections('select', []).text_options)
        self.assertFalse(compute_inspector_sections('select', ['rectangle'], has_text=False).text_options)
        self.assertTrue(compute_inspector_sections('select', ['rectangle'], has_text=True).text_options)
        self.assertTrue(compute_inspector_sections('select', ['text']).text_options)
        self.assertTrue(compute_inspector_sections('select', ['rectangle'], editing=True).text_options)

        self.assertEqual(compute_active_choice(['sans', 'sans']), 'sans')
        self.assertIsNone(compute_active_choice(['sans', 'draw']))
        self.assertIsNone(compute_active_choice(['M', None]))

    def test_legacy_serif_maps_to_draw_and_font_is_registered(self):
        from chalkboard.canvas.fonts import ensure_bundled_fonts
        from chalkboard.core.style import FONT_FAMILIES, normalize_font_family

        self.assertEqual(FONT_FAMILIES, (('draw', 'Draw'), ('sans', 'Sans'), ('mono', 'Mono')))
        self.assertEqual(DEFAULT_FONT_FAMILY, 'draw')
        self.assertEqual(normalize_font_family('serif'), 'draw')
        self.assertEqual(normalize_font_family('DRAW'), 'draw')
        registered = ensure_bundled_fonts()
        self.assertTrue(any('Shantell_Sans-Informal_Regular.ttf' in p for p in registered))


class TestTextOptionsExportsAndWrap(unittest.TestCase):
    def test_svg_and_png_export_font_family_size_and_alignment(self):
        doc = Document()
        rect = new_shape(
            ShapeType.RECTANGLE,
            0,
            0,
            150,
            80,
            text='Hello wide world wrapping test',
            font_family='draw',
            font_size=24.0,
            text_align='left',
        )
        txt = new_shape(
            ShapeType.TEXT,
            0,
            120,
            180,
            40,
            text='Right\nAligned',
            font_family='mono',
            font_size=32.0,
            text_align='right',
        )
        doc.add_shape(rect)
        doc.add_shape(txt)

        svg = export_svg_string(doc)
        ET.fromstring(svg)
        self.assertIn('Shantell Sans Informal', svg)
        self.assertIn('font-family="monospace"', svg)
        self.assertIn('font-size="22.00pt"', svg)
        self.assertIn('font-size="32.00pt"', svg)
        self.assertIn('text-anchor="start"', svg)
        self.assertIn('text-anchor="end"', svg)

        png = export_png_bytes(doc, scale=1)
        self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n'))

    def test_pango_wrap_is_consistent_across_zoom_and_larger_size_grows_box(self):
        text = 'WWWWWWWWWWWWWWWWWWWWWW'
        lines_100 = wrap_text_lines_pango(text, 100.0, 16.0, 'sans', 'center')
        for zoom in (0.5, 1.0, 2.0):
            scaled = wrap_text_lines_pango(text, 100.0 * zoom, 16.0 * zoom, 'sans', 'center')
            self.assertEqual(len(scaled), len(lines_100), f'zoom={zoom}')

        small_box = new_shape(ShapeType.RECTANGLE, 0, 0, 120, 48, text='Hello world', font_size=14.0)
        large_box = small_box.clone(new_id=True)
        large_box.font_size = 32.0
        self.assertGreater(
            measure_shape_text_height(large_box, large_box.text),
            measure_shape_text_height(small_box, small_box.text),
        )


if __name__ == '__main__':
    unittest.main()
