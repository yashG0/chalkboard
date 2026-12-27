# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-OS compatibility tests for .chalk archives, Unicode paths, and exports."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.core.style import DEFAULT_FONT_FAMILY, Style
from chalkboard.io.container import (
    asset_hash,
    clear_chalk_recovery,
    load_chalk,
    load_chalk_recovery,
    save_chalk,
    save_chalk_recovery,
)
from chalkboard.io.json import clear_recovery, load_recovery, save_recovery
from chalkboard.io.png import export_png_bytes
from chalkboard.io.svg import export_svg_string

_FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'cross_os_sample.chalk'


class TestCrossOsChalkCompatibility(unittest.TestCase):
    def test_committed_fixture_opens_with_assets_bindings_and_devanagari(self):
        self.assertTrue(_FIXTURE.is_file(), f'Missing fixture: {_FIXTURE}')
        # Every archive member must use POSIX forward slashes for cross-OS portability
        with zipfile.ZipFile(_FIXTURE, 'r') as zf:
            for name in zf.namelist():
                self.assertNotIn('\\', name)

        doc, cam, assets = load_chalk(_FIXTURE)
        self.assertEqual(doc.name, 'Cross-OS Sample')
        self.assertAlmostEqual(cam.zoom, 1.25)
        self.assertEqual(len(doc.shapes), 4)

        rect = doc.get_shape('rect-1')
        cyl = doc.get_shape('cyl-1')
        arr = doc.get_shape('arr-1')
        img = doc.get_shape('img-1')
        self.assertIsNotNone(rect)
        self.assertEqual(rect.text, 'नमस्ते चॉकबोर्ड')
        self.assertEqual(rect.font_family, DEFAULT_FONT_FAMILY)
        self.assertEqual(cyl.type, ShapeType.CYLINDER)
        self.assertEqual(arr.start_binding, 'rect-1')
        self.assertEqual(arr.end_binding, 'cyl-1')
        self.assertIn(img.asset_id, assets)
        self.assertTrue(assets[img.asset_id].startswith(b'\x89PNG\r\n\x1a\n'))
        self.assertEqual(asset_hash(assets[img.asset_id]), img.asset_id)

        # Export must succeed from loaded cross-OS fixture on every OS
        # Join <tspan> children because Pango wrap metrics vary across OSes/fonts.
        svg = export_svg_string(doc, dark=True, assets=assets)
        root = ET.fromstring(svg)
        svg_texts = [
            ' '.join(''.join(el.itertext()).split())
            for el in root.iter('{http://www.w3.org/2000/svg}text')
        ]
        self.assertIn('नमस्ते चॉकबोर्ड', svg_texts)
        png = export_png_bytes(doc, scale=1, dark=True, assets=assets)
        self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n'))

    def test_save_open_and_recovery_with_unicode_and_space_paths(self):
        doc, cam, assets = load_chalk(_FIXTURE)
        with tempfile.TemporaryDirectory() as tmp:
            nested = Path(tmp) / 'my boards नमस्ते'
            nested.mkdir(parents=True, exist_ok=True)
            out_path = nested / 'diagram 1.chalk'
            save_chalk(out_path, doc, cam, assets)
            with zipfile.ZipFile(out_path, 'r') as zf:
                for name in zf.namelist():
                    self.assertNotIn('\\', name)
            doc2, _cam2, assets2 = load_chalk(out_path)
            self.assertEqual(doc2.get_shape('rect-1').text, 'नमस्ते चॉकबोर्ड')
            self.assertEqual(assets2, assets)

            # Verify recovery round-trip respects isolated data dir on Linux/Windows
            with patch.dict(os.environ, {'XDG_DATA_HOME': str(nested), 'APPDATA': str(nested)}, clear=False):
                try:
                    save_recovery(doc, cam)
                    rec_json = load_recovery()
                    self.assertIsNotNone(rec_json)
                    self.assertEqual(rec_json[0].get_shape('cyl-1').type, ShapeType.CYLINDER)
                    clear_recovery()

                    save_chalk_recovery(doc, cam, assets)
                    rec_chalk = load_chalk_recovery()
                    self.assertIsNotNone(rec_chalk)
                    self.assertEqual(rec_chalk[2], assets)
                    clear_chalk_recovery()
                finally:
                    clear_recovery()
                    clear_chalk_recovery()


if __name__ == '__main__':
    unittest.main()
