# SPDX-License-Identifier: GPL-3.0-or-later
import io
import tempfile
import unittest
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


if __name__ == '__main__':
    unittest.main()
