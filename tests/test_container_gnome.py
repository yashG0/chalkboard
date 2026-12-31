# SPDX-License-Identifier: GPL-3.0-or-later
import io
import os
import tempfile
import unittest
from unittest import mock
import zipfile
from pathlib import Path

import cairo

from chalkboard.canvas.renderer import render_scene
from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.io.container import (
    asset_hash,
    is_safe_zip_member,
    load_board,
    load_chalk,
    save_chalk,
)
from chalkboard.io.json import DocumentError, save_document
from chalkboard.io.png import export_png_bytes
from chalkboard.io.svg import export_svg_string


def _tiny_png_bytes() -> bytes:
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 16, 16)
    cr = cairo.Context(surf)
    cr.set_source_rgb(0.2, 0.5, 0.9)
    cr.paint()
    buf = io.BytesIO()
    surf.write_to_png(buf)
    return buf.getvalue()


class TestChalkContainerAndImages(unittest.TestCase):
    def test_is_safe_zip_member_rejects_traversal(self):
        self.assertTrue(is_safe_zip_member('document.json'))
        self.assertTrue(is_safe_zip_member('assets/abc123'))
        self.assertFalse(is_safe_zip_member('../evil.json'))
        self.assertFalse(is_safe_zip_member('/etc/passwd'))
        self.assertFalse(is_safe_zip_member('assets\\evil'))

    def test_save_and_load_chalk_with_deduplicated_assets(self):
        png = _tiny_png_bytes()
        aid = asset_hash(png)
        img1 = new_shape(ShapeType.IMAGE, 10, 10, 64, 64, asset_id=aid)
        img2 = new_shape(ShapeType.IMAGE, 100, 10, 64, 64, asset_id=aid)
        doc = Document(name='Screenshots', shapes=[img1, img2])
        cam = Camera(x=-10, y=-20, zoom=1.5)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'board.chalk'
            save_chalk(path, doc, cam, {aid: png, 'unused': b'ignored'})
            self.assertTrue(zipfile.is_zipfile(path))
            with zipfile.ZipFile(path, 'r') as zf:
                names = zf.namelist()
                self.assertIn('document.json', names)
                self.assertIn(f'assets/{aid}', names)
                self.assertNotIn('assets/unused', names)

            loaded_doc, loaded_cam, loaded_assets = load_chalk(path)
            self.assertEqual(loaded_doc.name, 'Screenshots')
            self.assertEqual(len(loaded_doc.shapes), 2)
            self.assertEqual(loaded_assets[aid], png)
            self.assertAlmostEqual(loaded_cam.zoom, 1.5)

    def test_load_chalk_rejects_unsafe_zip_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'bad.chalk'
            with zipfile.ZipFile(bad, 'w') as zf:
                zf.writestr('../escape.txt', 'boom')
                zf.writestr('document.json', '{"schema_version": 1, "shapes": []}')
            with self.assertRaises(DocumentError):
                load_chalk(bad)

    def test_load_board_opens_legacy_json_and_chalk(self):
        doc = Document(name='LegacyBoard', shapes=[new_shape(ShapeType.RECTANGLE, 0, 0, 50, 50)])
        with tempfile.TemporaryDirectory() as tmp:
            legacy = Path(tmp) / 'old.chalkboard.json'
            save_document(legacy, doc, Camera(zoom=2.0))
            ld, lc, assets = load_board(legacy)
            self.assertEqual(ld.name, 'LegacyBoard')
            self.assertEqual(assets, {})
            self.assertAlmostEqual(lc.zoom, 2.0)

    def test_render_and_export_image_shape(self):
        png = _tiny_png_bytes()
        aid = asset_hash(png)
        img = new_shape(ShapeType.IMAGE, 20, 20, 64, 64, asset_id=aid)
        doc = Document(shapes=[img])
        assets = {aid: png}

        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 160, 160)
        ctx = cairo.Context(surf)
        render_scene(ctx, Camera(), doc.shapes, 160, 160, assets=assets)
        self.assertGreater(sum(surf.get_data()), 0)

        svg = export_svg_string(doc, assets=assets)
        self.assertIn('data:image/png;base64,', svg)

        exported_png = export_png_bytes(doc, scale=1, assets=assets)
        self.assertTrue(exported_png.startswith(b'\x89PNG\r\n\x1a\n'))

    def test_save_chalk_fsyncs_temp_and_parent_dir_in_order(self):
        doc = Document(name='Ordered', shapes=[new_shape(ShapeType.RECTANGLE, 0, 0, 40, 40)])
        events: list[str] = []
        real_fsync = os.fsync
        real_replace = os.replace

        def tracking_fsync(fd):
            events.append('fsync_tmp')
            return real_fsync(fd)

        def tracking_replace(src, dst):
            events.append('replace')
            return real_replace(src, dst)

        def tracking_fsync_dir(directory):
            self.assertEqual(directory, target.parent)
            events.append('fsync_dir')

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'board.chalk'
            with (
                mock.patch('chalkboard.io.container.os.fsync', side_effect=tracking_fsync),
                mock.patch('chalkboard.io.container.os.replace', side_effect=tracking_replace),
                mock.patch('chalkboard.io.container._fsync_directory', side_effect=tracking_fsync_dir),
            ):
                save_chalk(target, doc)

            self.assertEqual(events, ['fsync_tmp', 'replace', 'fsync_dir'])
            self.assertEqual(list(Path(tmp).glob('*.tmp')), [])

    def test_fsync_directory_on_posix_and_skips_on_windows(self):
        from chalkboard.io.json import fsync_directory

        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with (
                mock.patch('chalkboard.io.json.os.name', 'posix'),
                mock.patch('chalkboard.io.json.os.open', return_value=42) as mock_open,
                mock.patch('chalkboard.io.json.os.fsync') as mock_fsync,
                mock.patch('chalkboard.io.json.os.close') as mock_close,
            ):
                fsync_directory(directory)
            mock_open.assert_called_once()
            mock_fsync.assert_called_once_with(42)
            mock_close.assert_called_once_with(42)

            with (
                mock.patch('chalkboard.io.json.os.name', 'nt'),
                mock.patch('chalkboard.io.json.os.open') as mock_open,
                mock.patch('chalkboard.io.json.os.fsync') as mock_fsync,
            ):
                fsync_directory(directory)
            mock_open.assert_not_called()
            mock_fsync.assert_not_called()

    def test_all_writers_use_atomic_fsync_and_preserve_on_failure(self):
        from chalkboard.io.json import save_preferences
        from chalkboard.io.png import export_png
        from chalkboard.io.svg import export_svg

        doc = Document(name='Safe', shapes=[new_shape(ShapeType.RECTANGLE, 0, 0, 40, 40)])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cases = [
                ('doc', root / 'a.chalkboard.json', lambda p: save_document(p, doc)),
                ('prefs', root / 'prefs.json', lambda p: save_preferences({'color_scheme': 'dark'}, path=p)),
                ('svg', root / 'out.svg', lambda p: export_svg(p, doc)),
                ('png', root / 'out.png', lambda p: export_png(p, doc)),
            ]
            for label, target, writer in cases:
                with self.subTest(writer=label):
                    writer(target)
                    original = target.read_bytes()
                    with (
                        mock.patch('chalkboard.io.json.os.fsync', side_effect=OSError('fsync boom')),
                        mock.patch('chalkboard.io.json.os.replace') as mock_replace,
                    ):
                        with self.assertRaises(OSError):
                            writer(target)
                    mock_replace.assert_not_called()
                    self.assertEqual(target.read_bytes(), original)
                    self.assertEqual(list(root.glob('*.tmp')), [])

    def test_failed_save_chalk_leaves_existing_file_and_cleans_temp(self):
        old_doc = Document(name='Original', shapes=[new_shape(ShapeType.RECTANGLE, 0, 0, 30, 30)])
        bad_shape = new_shape(ShapeType.IMAGE, 10, 10, 40, 40, asset_id='huge')
        new_doc = Document(name='Replacement', shapes=[bad_shape])

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'board.chalk'
            save_chalk(target, old_doc)
            original_bytes = target.read_bytes()

            # 1) Write error (oversized asset) leaves original intact and removes temp file
            with self.assertRaises(DocumentError):
                save_chalk(
                    target,
                    new_doc,
                    assets={'huge': b'0' * (25 * 1024 * 1024 + 1)},
                )
            self.assertEqual(target.read_bytes(), original_bytes)
            self.assertEqual(list(Path(tmp).glob('*.tmp')), [])

            # 2) Temp-file fsync failure skips replace, leaves original intact, and removes temp file
            with (
                mock.patch('chalkboard.io.container.os.fsync', side_effect=OSError('fsync failed')),
                mock.patch('chalkboard.io.container.os.replace') as mock_replace,
            ):
                with self.assertRaises(OSError):
                    save_chalk(target, Document(name='Updated'))
            mock_replace.assert_not_called()
            self.assertEqual(target.read_bytes(), original_bytes)
            self.assertEqual(list(Path(tmp).glob('*.tmp')), [])

            # 3) Replace failure leaves original intact and removes temp file
            with mock.patch('chalkboard.io.container.os.replace', side_effect=OSError('replace failed')):
                with self.assertRaises(OSError):
                    save_chalk(target, Document(name='Updated2'))
            self.assertEqual(target.read_bytes(), original_bytes)
            self.assertEqual(list(Path(tmp).glob('*.tmp')), [])

            loaded_doc, _cam, _assets = load_chalk(target)
            self.assertEqual(loaded_doc.name, 'Original')


if __name__ == '__main__':
    unittest.main()
