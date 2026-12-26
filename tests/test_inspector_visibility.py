# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-free unit tests for contextual inspector visibility and swatch helpers."""

import unittest

from chalkboard.core.style import (
    DEFAULT_DARK_STROKE_HEX,
    DEFAULT_STROKE,
    InspectorSections,
    Style,
    compute_active_swatch,
    compute_inspector_sections,
    resolve_swatch_color,
)


class TestInspectorVisibility(unittest.TestCase):
    def test_select_and_eraser_with_nothing_selected_hide_panel(self):
        for tool in ('select', 'eraser', 'frame'):
            sec = compute_inspector_sections(tool, [])
            self.assertFalse(sec.visible, tool)
            self.assertEqual(sec, InspectorSections())

        forced = compute_inspector_sections('select', [], force_open=True)
        self.assertTrue(forced.visible)
        self.assertTrue(forced.stroke)
        self.assertTrue(forced.fill)
        self.assertTrue(forced.stroke_width)
        self.assertTrue(forced.stroke_style)
        self.assertTrue(forced.rough)
        self.assertFalse(forced.opacity)
        self.assertFalse(forced.layers)

    def test_box_drawing_tools_show_creation_styles_only(self):
        for tool in ('rectangle', 'ellipse', 'diamond'):
            sec = compute_inspector_sections(tool, [])
            self.assertTrue(sec.visible)
            self.assertTrue(sec.stroke)
            self.assertTrue(sec.fill)
            self.assertTrue(sec.stroke_width)
            self.assertTrue(sec.stroke_style)
            self.assertTrue(sec.rough)
            self.assertFalse(sec.opacity)
            self.assertFalse(sec.layers)
            self.assertFalse(sec.align)
            self.assertFalse(sec.distribute)

    def test_line_and_arrow_hide_fill(self):
        for tool in ('line', 'arrow'):
            sec = compute_inspector_sections(tool, [])
            self.assertTrue(sec.stroke)
            self.assertFalse(sec.fill)
            self.assertTrue(sec.stroke_width)
            self.assertTrue(sec.stroke_style)
            self.assertTrue(sec.rough)
            self.assertFalse(sec.opacity)
            self.assertFalse(sec.layers)

        for shape in ('line', 'arrow'):
            sec = compute_inspector_sections('select', [shape])
            self.assertTrue(sec.stroke)
            self.assertFalse(sec.fill)
            self.assertTrue(sec.stroke_width)
            self.assertTrue(sec.stroke_style)
            self.assertTrue(sec.rough)
            self.assertTrue(sec.opacity)
            self.assertTrue(sec.layers)
            self.assertFalse(sec.align)
            self.assertFalse(sec.distribute)

    def test_freehand_highlighter_text_note_frame_image_rules(self):
        fh = compute_inspector_sections('freehand', [])
        self.assertTrue(fh.stroke)
        self.assertFalse(fh.fill)
        self.assertTrue(fh.stroke_width)
        self.assertTrue(fh.stroke_style)
        self.assertFalse(fh.rough)

        hl = compute_inspector_sections('highlighter', [])
        self.assertTrue(hl.stroke)
        self.assertFalse(hl.fill)
        self.assertTrue(hl.stroke_width)
        self.assertFalse(hl.stroke_style)
        self.assertFalse(hl.rough)

        txt = compute_inspector_sections('text', [])
        self.assertTrue(txt.stroke)
        self.assertFalse(txt.fill)
        self.assertFalse(txt.stroke_width)
        self.assertFalse(txt.stroke_style)
        self.assertFalse(txt.rough)

        note = compute_inspector_sections('note', [])
        self.assertFalse(note.stroke)
        self.assertTrue(note.fill)
        self.assertFalse(note.stroke_width)
        self.assertFalse(note.stroke_style)
        self.assertFalse(note.rough)

        img = compute_inspector_sections('select', ['image'])
        self.assertFalse(img.stroke)
        self.assertFalse(img.fill)
        self.assertTrue(img.opacity)
        self.assertTrue(img.layers)
        self.assertFalse(img.align)

        frm = compute_inspector_sections('select', ['frame'])
        self.assertFalse(frm.stroke)
        self.assertFalse(frm.fill)
        self.assertTrue(frm.opacity)
        self.assertTrue(frm.layers)

    def test_multi_selection_adds_align_and_distribute(self):
        two = compute_inspector_sections('select', ['rectangle', 'line'])
        self.assertTrue(two.stroke)
        self.assertTrue(two.fill)  # rectangle uses fill
        self.assertTrue(two.opacity)
        self.assertTrue(two.layers)
        self.assertTrue(two.align)
        self.assertFalse(two.distribute)

        three = compute_inspector_sections('select', ['line', 'arrow', 'line'])
        self.assertFalse(three.fill)
        self.assertTrue(three.align)
        self.assertTrue(three.distribute)


class TestSwatchHelpers(unittest.TestCase):
    def test_active_swatch_ring_logic(self):
        self.assertEqual(compute_active_swatch([], '#3584E4'), '#3584e4')
        self.assertEqual(compute_active_swatch(['#222222', '#222222'], '#3584e4'), '#222222')
        self.assertIsNone(compute_active_swatch(['#222222', '#e01b24'], '#222222'))

    def test_default_stroke_swatch_adapts_without_changing_saved_value(self):
        self.assertEqual(resolve_swatch_color(DEFAULT_STROKE, dark=False), '#222222')
        self.assertEqual(resolve_swatch_color(DEFAULT_STROKE, dark=True), DEFAULT_DARK_STROKE_HEX)
        self.assertEqual(resolve_swatch_color('#3584e4', dark=True), '#3584e4')
        self.assertEqual(Style().stroke, '#222222')
        self.assertEqual(Style().to_dict()['stroke'], '#222222')


if __name__ == '__main__':
    unittest.main()
