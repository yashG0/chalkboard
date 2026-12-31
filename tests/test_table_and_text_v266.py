# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit and rendering tests for v2.6.6: Database Table shape & tldraw-style text fixes."""

import unittest

import cairo

from chalkboard.canvas.renderer import ShapeRenderCache, draw_shape, measure_text_shape_size
from chalkboard.core.document import Document
from chalkboard.core.geometry import compute_connector_endpoints
from chalkboard.core.hit_test import (
    hit_test_table_add_field,
    point_in_shape,
    table_add_field_rect,
    table_hit_part,
)
from chalkboard.core.history import History, UpdateFieldsCommand
from chalkboard.core.shape import (
    TABLE_DEFAULT_WIDTH,
    TABLE_HEADER_H,
    TABLE_ROW_H,
    Shape,
    ShapeType,
    default_table_columns,
    new_shape,
    table_min_height,
)
from chalkboard.core.style import Style, compute_inspector_sections
from chalkboard.io.svg import export_svg_string


class TestTableShape(unittest.TestCase):
    def _make_users_table(self) -> Shape:
        cols = [
            {'name': 'id', 'type': 'UUID', 'key': 'PK'},
            {'name': 'email', 'type': 'TEXT', 'key': 'UQ'},
            {'name': 'org_id', 'type': 'UUID', 'key': 'FK'},
        ]
        return new_shape(
            ShapeType.TABLE,
            100.0,
            100.0,
            TABLE_DEFAULT_WIDTH,
            table_min_height(cols),
            table_title='users',
            table_columns=cols,
        )

    def test_default_columns_only_id(self):
        self.assertEqual(default_table_columns(), [{'name': 'id', 'type': 'UUID', 'key': 'PK'}])

    def test_table_font_family_survives_add_command_and_round_trip(self):
        from chalkboard.core.history import AddShapesCommand

        cols = default_table_columns()
        tbl = new_shape(
            ShapeType.TABLE,
            100.0,
            100.0,
            TABLE_DEFAULT_WIDTH,
            table_min_height(cols),
            table_title='users',
            table_columns=cols,
            font_family='sans',
        )
        doc = Document()
        History().execute(AddShapesCommand([tbl]), doc)
        self.assertEqual(doc.get_shape(tbl.id).font_family, 'sans')
        self.assertEqual(Shape.from_dict(tbl.to_dict()).font_family, 'sans')

    def test_serialization_and_clone_isolation(self):
        tbl = self._make_users_table()
        raw = tbl.to_dict()
        self.assertEqual(raw['type'], 'table')
        self.assertEqual(raw['table_title'], 'users')
        self.assertEqual(len(raw['table_columns']), 3)

        restored = Shape.from_dict(raw)
        self.assertEqual(restored.type, ShapeType.TABLE)
        self.assertEqual(restored.table_title, 'users')
        self.assertEqual(restored.table_columns, tbl.table_columns)

        cloned = tbl.clone(new_id=True)
        cloned.table_columns[0]['name'] = 'user_id'
        cloned.table_title = 'accounts'
        self.assertEqual(tbl.table_title, 'users')
        self.assertEqual(tbl.table_columns[0]['name'], 'id')

    def test_non_table_omits_table_fields_from_dict(self):
        rect = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 60)
        raw = rect.to_dict()
        self.assertNotIn('table_title', raw)
        self.assertNotIn('table_columns', raw)

    def test_hit_testing_and_row_parts(self):
        tbl = self._make_users_table()
        self.assertTrue(point_in_shape(tbl, 150.0, 115.0))
        self.assertEqual(table_hit_part(tbl, 150.0, 100.0 + TABLE_HEADER_H * 0.5), ('header', -1))
        self.assertEqual(table_hit_part(tbl, 150.0, 100.0 + TABLE_HEADER_H + TABLE_ROW_H * 0.5), ('row', 0))
        self.assertEqual(table_hit_part(tbl, 150.0, 100.0 + TABLE_HEADER_H + TABLE_ROW_H * 1.5), ('row', 1))
        self.assertEqual(table_hit_part(tbl, 150.0, 100.0 + TABLE_HEADER_H + TABLE_ROW_H * 2.5), ('row', 2))

    def test_undo_redo_schema_updates(self):
        doc = Document()
        history = History()
        tbl = self._make_users_table()
        doc.add_shape(tbl)

        old_cols = [dict(c) for c in tbl.table_columns]
        new_cols = old_cols + [{'name': 'created_at', 'type': 'TIMESTAMPTZ', 'key': ''}]
        cmd = UpdateFieldsCommand(
            {tbl.id: {'table_title': 'users', 'table_columns': old_cols}},
            {tbl.id: {'table_title': 'members', 'table_columns': new_cols}},
        )
        history.execute(cmd, doc)
        self.assertEqual(doc.get_shape(tbl.id).table_title, 'members')
        self.assertEqual(len(doc.get_shape(tbl.id).table_columns), 4)

        self.assertTrue(history.undo(doc))
        self.assertEqual(doc.get_shape(tbl.id).table_title, 'users')
        self.assertEqual(len(doc.get_shape(tbl.id).table_columns), 3)

        self.assertTrue(history.redo(doc))
        self.assertEqual(doc.get_shape(tbl.id).table_title, 'members')
        self.assertEqual(len(doc.get_shape(tbl.id).table_columns), 4)

    def test_inspector_sections_enable_table_editor(self):
        sec_single = compute_inspector_sections('select', ['table'])
        self.assertTrue(sec_single.table)
        self.assertTrue(sec_single.stroke)
        self.assertTrue(sec_single.fill)
        sec_multi = compute_inspector_sections('select', ['table', 'rectangle'])
        self.assertFalse(sec_multi.table)

    def test_arrow_binding_pins_to_table_edges(self):
        t1 = self._make_users_table()
        t2 = new_shape(
            ShapeType.TABLE,
            480.0,
            100.0,
            TABLE_DEFAULT_WIDTH,
            table_min_height(default_table_columns()),
            table_title='orders',
            table_columns=default_table_columns(),
        )
        (sx, sy), (ex, ey) = compute_connector_endpoints(
            t1,
            t2,
            start_anchor=(1.0, 0.8),
            end_anchor=(0.0, 0.4),
        )
        # Right border of t1 -> left border of t2 with exact gap (4.0)
        self.assertAlmostEqual(sx, t1.x + t1.width + 4.0, places=2)
        self.assertAlmostEqual(ex, t2.x - 4.0, places=2)
        self.assertNotAlmostEqual(sy, ey, places=1)

    def test_cairo_and_svg_export_render_table(self):
        tbl = self._make_users_table()
        for dark in (False, True):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 400, 300)
            cr = cairo.Context(surf)
            draw_shape(cr, tbl, dark=dark)
            # Ensure rough/sketchy rendering also executes cleanly
            tbl.style = Style(rough=True)
            draw_shape(cr, tbl, dark=dark)
            tbl.style = Style(rough=False)
            cache = ShapeRenderCache()
            cache.get_entry(tbl, dark=dark, zoom=1.0, device_scale=1.0)

        doc = Document(shapes=[tbl])
        svg = export_svg_string(doc, dark=True)
        self.assertIn('users', svg)
        self.assertIn('PK', svg)
        self.assertIn('UUID', svg)
        self.assertIn('email', svg)
        self.assertIn('org_id', svg)

    def test_add_field_pill_geometry_and_hit_test(self):
        tbl = self._make_users_table()
        rect = table_add_field_rect(tbl, zoom=1.0)
        self.assertIsNotNone(rect)
        rx1, ry1, rx2, ry2 = rect
        # Below the bottom edge and clear of the south resize handle
        self.assertGreater(ry1, tbl.y + tbl.height + 10.0)
        self.assertTrue(hit_test_table_add_field(tbl, (rx1 + rx2) / 2.0, (ry1 + ry2) / 2.0, zoom=1.0))
        self.assertFalse(hit_test_table_add_field(tbl, tbl.x + 10.0, tbl.y + 10.0, zoom=1.0))

        # Hidden when locked or rotated
        tbl.locked = True
        self.assertIsNone(table_add_field_rect(tbl, zoom=1.0))
        tbl.locked = False
        tbl.rotation = 0.25
        self.assertIsNone(table_add_field_rect(tbl, zoom=1.0))

        # Selection overlay draws cleanly with a table selected
        from chalkboard.canvas.renderer import draw_selection_overlay
        from chalkboard.core.camera import Camera

        tbl.rotation = 0.0
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 360)
        cr = cairo.Context(surf)
        draw_selection_overlay(cr, Camera(), [tbl], dark=True)


class TestTldrawTextBehaviour(unittest.TestCase):
    def test_text_wraps_cleanly_when_constrained(self):
        w_free, h_free = measure_text_shape_size('this is yash gaurkar', 18.0, 'draw')
        w_wrap, h_wrap = measure_text_shape_size('this is yash gaurkar', 18.0, 'draw', max_width=140.0)
        self.assertGreater(w_free, w_wrap)
        self.assertGreater(h_wrap, h_free)

    def test_editor_overlay_does_not_clamp_multiline_height(self):
        from pathlib import Path

        src = (
            Path(__file__).resolve().parent.parent
            / 'src'
            / 'chalkboard'
            / 'canvas'
            / 'text_overlay.py'
        ).read_text(encoding='utf-8')
        self.assertNotIn('min(h, min_line_h)', src)
        self.assertIn('measure_wrapped_text_height', src)
        self.assertIn('self._view.set_size_request(w, view_h)', src)

    def test_editor_overlay_supports_explicit_color_and_bold(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent / 'src' / 'chalkboard'
        overlay_src = (root / 'canvas' / 'text_overlay.py').read_text(encoding='utf-8')
        window_src = (root / 'window.py').read_text(encoding='utf-8')
        self.assertIn('text_color: str | None = None', overlay_src)
        self.assertIn('font-weight: bold;', overlay_src)
        self.assertIn("return '#242426', False", window_src)
        self.assertIn('def _editor_text_style', window_src)

    def test_widget_pops_font_family_before_new_shape(self):
        from pathlib import Path

        src = (
            Path(__file__).resolve().parent.parent
            / 'src'
            / 'chalkboard'
            / 'canvas'
            / 'widget.py'
        ).read_text(encoding='utf-8')
        self.assertIn("shape_font_family = extra.pop('font_family', self.active_font_family)", src)
        self.assertIn('font_family=shape_font_family,', src)


if __name__ == '__main__':
    unittest.main()
