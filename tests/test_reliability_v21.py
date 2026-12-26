# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests for v2.1.0 reliability, distribution, and consistency checks."""

import ast
import io
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

import cairo

from chalkboard.config import APP_VERSION
from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.history import DeleteShapesCommand, History, ShapeTransform, TransformShapesCommand
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.io.container import (
    asset_hash,
    clear_chalk_recovery,
    load_chalk,
    load_chalk_recovery,
    save_chalk,
    save_chalk_recovery,
)
from chalkboard.io.json import DocumentError
from chalkboard.io.png import export_png
from chalkboard.io.svg import export_svg

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_sample_png(width: int = 16, height: int = 16) -> bytes:
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    cr = cairo.Context(surf)
    cr.set_source_rgba(0.9, 0.2, 0.4, 1.0)
    cr.rectangle(0, 0, width, height)
    cr.fill()
    buf = io.BytesIO()
    surf.write_to_png(buf)
    return buf.getvalue()


class TestExportWithAssets(unittest.TestCase):
    def test_export_png_and_svg_preserve_embedded_assets(self):
        png_bytes = _make_sample_png(24, 24)
        aid = asset_hash(png_bytes)
        assets = {aid: png_bytes}
        doc = Document(name='Image Board')
        doc.add_shape(new_shape(ShapeType.IMAGE, 10, 10, 64, 64, asset_id=aid))

        with tempfile.TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / 'board.svg'
            png_path = Path(tmp) / 'board.png'
            export_svg(svg_path, doc, assets=assets)
            export_png(png_path, doc, scale=1, transparent=True, assets=assets)

            svg_text = svg_path.read_text(encoding='utf-8')
            self.assertIn('data:image/png;base64,', svg_text)

            out_surf = cairo.ImageSurface.create_from_png(str(png_path))
            data = bytes(out_surf.get_data())
            # Ensure image pixels actually rendered (non-zero alpha/color channels)
            self.assertTrue(any(b != 0 for b in data))


class TestBoundArrowUndoRedo(unittest.TestCase):
    def test_delete_bound_shape_undo_restores_arrow_binding_and_endpoints(self):
        doc = Document()
        history = History()
        a = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 60)
        b = new_shape(ShapeType.RECTANGLE, 240, 20, 100, 60)
        arr = new_shape(ShapeType.ARROW, 0, 0, 10, 10, start_binding=a.id, end_binding=b.id)
        doc.add_shape(a)
        doc.add_shape(b)
        doc.add_shape(arr)
        doc.update_bindings()

        saved_arr = doc.get_shape(arr.id)
        before_geom = (saved_arr.x, saved_arr.y, saved_arr.width, saved_arr.height)

        cmd = DeleteShapesCommand(doc, [b.id])
        history.execute(cmd, doc)
        self.assertIsNone(doc.get_shape(b.id))
        self.assertIsNone(doc.get_shape(arr.id).end_binding)

        self.assertTrue(history.undo(doc))
        self.assertIsNotNone(doc.get_shape(b.id))
        restored_arr = doc.get_shape(arr.id)
        self.assertEqual(restored_arr.start_binding, a.id)
        self.assertEqual(restored_arr.end_binding, b.id)
        self.assertAlmostEqual(restored_arr.x, before_geom[0], places=6)
        self.assertAlmostEqual(restored_arr.y, before_geom[1], places=6)
        self.assertAlmostEqual(restored_arr.width, before_geom[2], places=6)
        self.assertAlmostEqual(restored_arr.height, before_geom[3], places=6)

        self.assertTrue(history.redo(doc))
        self.assertIsNone(doc.get_shape(b.id))
        self.assertIsNone(doc.get_shape(arr.id).end_binding)

    def test_delete_both_shape_and_arrow_undo_restores_both_bound(self):
        doc = Document()
        history = History()
        a = new_shape(ShapeType.RECTANGLE, 0, 0, 100, 60)
        b = new_shape(ShapeType.RECTANGLE, 220, 0, 100, 60)
        arr = new_shape(ShapeType.ARROW, 0, 0, 10, 10, start_binding=a.id, end_binding=b.id)
        doc.add_shape(a)
        doc.add_shape(b)
        doc.add_shape(arr)
        doc.update_bindings()

        history.execute(DeleteShapesCommand(doc, [b.id, arr.id]), doc)
        self.assertIsNone(doc.get_shape(b.id))
        self.assertIsNone(doc.get_shape(arr.id))

        history.undo(doc)
        self.assertIsNotNone(doc.get_shape(b.id))
        self.assertEqual(doc.get_shape(arr.id).end_binding, b.id)
        self.assertEqual(doc.get_shape(arr.id).start_binding, a.id)


class TestRecoveryAndCorruption(unittest.TestCase):
    def test_chalk_recovery_round_trip_with_assets(self):
        png_bytes = _make_sample_png(12, 12)
        aid = asset_hash(png_bytes)
        doc = Document(name='Unsaved With Image')
        doc.add_shape(new_shape(ShapeType.IMAGE, 5, 5, 48, 48, asset_id=aid))
        cam = Camera(x=42.0, y=-17.0, zoom=1.5)

        with tempfile.TemporaryDirectory() as tmp:
            rec_path = Path(tmp) / 'recovery.chalk'
            save_chalk_recovery(doc, cam, {aid: png_bytes}, path=rec_path)
            loaded = load_chalk_recovery(path=rec_path)
            self.assertIsNotNone(loaded)
            r_doc, r_cam, r_assets = loaded
            self.assertEqual(r_doc.name, 'Unsaved With Image')
            self.assertEqual((r_cam.x, r_cam.y, r_cam.zoom), (42.0, -17.0, 1.5))
            self.assertEqual(r_assets[aid], png_bytes)

            clear_chalk_recovery(path=rec_path)
            self.assertIsNone(load_chalk_recovery(path=rec_path))

            # Corrupted recovery file must degrade cleanly to None
            rec_path.write_bytes(b'not a zip archive at all')
            self.assertIsNone(load_chalk_recovery(path=rec_path))

    def test_corrupted_chalk_archives_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'bad.chalk'
            bad.write_bytes(b'PK\x03\x04truncated')
            with self.assertRaises(DocumentError):
                load_chalk(bad)

            missing_doc = Path(tmp) / 'missing_doc.chalk'
            with zipfile.ZipFile(missing_doc, 'w') as zf:
                zf.writestr('notes.txt', 'hello')
            with self.assertRaises(DocumentError):
                load_chalk(missing_doc)

            traversal = Path(tmp) / 'traversal.chalk'
            with zipfile.ZipFile(traversal, 'w') as zf:
                zf.writestr('../evil.txt', 'nope')
            with self.assertRaises(DocumentError):
                load_chalk(traversal)


class TestLargeDocumentStress(unittest.TestCase):
    def test_large_document_save_load_and_undo(self):
        doc = Document(name='Stress 1500')
        shapes = [
            new_shape(ShapeType.RECTANGLE, (i % 50) * 60.0, (i // 50) * 40.0, 48.0, 30.0)
            for i in range(1500)
        ]
        doc.shapes.extend(shapes)
        doc._ensure_z_indices()

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'large.chalk'
            save_chalk(path, doc, Camera(x=-100.0, y=-50.0, zoom=0.75))
            loaded_doc, loaded_cam, _assets = load_chalk(path)
            self.assertEqual(len(loaded_doc.shapes), 1500)
            self.assertAlmostEqual(loaded_cam.zoom, 0.75)

            history = History()
            target = loaded_doc.shapes[0]
            before = {target.id: ShapeTransform.from_shape(target)}
            after = {
                target.id: ShapeTransform(
                    x=target.x + 100.0,
                    y=target.y + 50.0,
                    width=target.width,
                    height=target.height,
                    rotation=target.rotation,
                )
            }
            history.execute(TransformShapesCommand(before, after), loaded_doc)
            self.assertEqual(loaded_doc.get_shape(target.id).x, target.x)
            history.undo(loaded_doc)
            self.assertEqual(loaded_doc.get_shape(target.id).x, before[target.id].x)


class TestRepositoryConsistency(unittest.TestCase):
    def test_version_consistency(self):
        meson_text = (REPO_ROOT / 'meson.build').read_text(encoding='utf-8')
        pyproject_text = (REPO_ROOT / 'pyproject.toml').read_text(encoding='utf-8')
        m_meson = re.search(r"version\s*:\s*'([^']+)'", meson_text)
        m_pyproj = re.search(r'version\s*=\s*"([^"]+)"', pyproject_text)
        self.assertIsNotNone(m_meson)
        self.assertIsNotNone(m_pyproj)
        self.assertEqual(m_meson.group(1), APP_VERSION)
        self.assertEqual(m_pyproj.group(1), APP_VERSION)

    def test_core_has_no_gtk_or_pango_imports(self):
        forbidden = ('gi', 'Gtk', 'Gdk', 'Adw', 'Pango', 'cairo')
        for path in sorted((REPO_ROOT / 'src' / 'chalkboard' / 'core').rglob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(
                            any(bad in alias.name for bad in forbidden),
                            f'Forbidden import {alias.name!r} in {path}',
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertFalse(
                        any(bad in node.module for bad in forbidden),
                        f'Forbidden import {node.module!r} in {path}',
                    )

    def test_src_meson_build_lists_all_python_modules(self):
        meson_src = (REPO_ROOT / 'src' / 'meson.build').read_text(encoding='utf-8')
        listed = set(re.findall(r"'chalkboard/[^']+\.py'", meson_src))
        actual = {
            f"'{p.relative_to(REPO_ROOT / 'src').as_posix()}'"
            for p in (REPO_ROOT / 'src' / 'chalkboard').rglob('*.py')
        }
        self.assertEqual(listed, actual)

    def test_corner_radius_preference_clamped_and_exported(self):
        from chalkboard.io.json import (
            DEFAULT_CORNER_RADIUS,
            MAX_CORNER_RADIUS,
            MIN_CORNER_RADIUS,
            clamp_corner_radius,
            load_preferences,
            save_preferences,
        )
        from chalkboard.io.svg import export_svg_string

        self.assertEqual(clamp_corner_radius(-5), MIN_CORNER_RADIUS)
        self.assertEqual(clamp_corner_radius(999), MAX_CORNER_RADIUS)
        self.assertEqual(clamp_corner_radius('bad'), DEFAULT_CORNER_RADIUS)
        self.assertEqual(clamp_corner_radius(12.4), 12)

        with tempfile.TemporaryDirectory() as tmp:
            ppath = Path(tmp) / 'prefs.json'
            save_preferences({'corner_radius': 100}, path=ppath)
            self.assertEqual(load_preferences(path=ppath)['corner_radius'], MAX_CORNER_RADIUS)
            save_preferences({'corner_radius': -10}, path=ppath)
            self.assertEqual(load_preferences(path=ppath)['corner_radius'], MIN_CORNER_RADIUS)

        doc = Document()
        doc.add_shape(new_shape(ShapeType.RECTANGLE, 0, 0, 120, 80))
        svg_sharp = export_svg_string(doc, corner_radius=0)
        svg_round = export_svg_string(doc, corner_radius=12)
        self.assertIn('rx="0.00"', svg_sharp)
        self.assertIn('rx="12.00"', svg_round)


if __name__ == '__main__':
    unittest.main()
