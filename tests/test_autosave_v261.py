# SPDX-License-Identifier: GPL-3.0-or-later
"""Behavioural regression tests for ChalkboardWindow._on_autosave()."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC_DIR = _REPO_ROOT / 'src'
_GRESOURCE_CANDIDATES = (
    _REPO_ROOT / 'builddir' / 'src' / 'chalkboard.gresource',
)

_HELPER = r"""
import os
import sys
import threading
import time

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gio

gresource_path = sys.argv[1]
mode = sys.argv[2]  # 'json' or 'chalk'

res = Gio.Resource.load(gresource_path)
res._register()

from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.io.container import default_chalk_recovery_path, load_chalk_recovery
from chalkboard.io.json import default_recovery_path, load_recovery
from chalkboard.window import ChalkboardWindow

# Use a unique non-existent app id so we never collide with a running instance.
app = Adw.Application(application_id='me.yashgaurkar.Chalkboard.AutosaveTest')
app.register(None)
win = ChalkboardWindow(application=app)
try:
    shape = new_shape(ShapeType.RECTANGLE, 12, 34, 140, 80, text='Saved Me')
    win.canvas.document.add_shape(shape)
    if mode == 'chalk':
        img = new_shape(ShapeType.IMAGE, 200, 34, 100, 80, asset_id='img-1')
        win.canvas.document.add_shape(img)
        win.canvas.assets['img-1'] = b'\x89PNG\r\n\x1a\nfake'
    else:
        win.canvas.assets.clear()
    win._dirty = True

    win._on_autosave()

    # Wait for the "chalkboard-autosave" worker thread to finish
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        workers = [t for t in threading.enumerate() if t.name == 'chalkboard-autosave']
        if not workers:
            break
        for t in workers:
            t.join(timeout=0.5)
        time.sleep(0.01)

    if mode == 'chalk':
        path = default_chalk_recovery_path()
        assert path.exists(), f'Expected recovery file at {path}'
        rec = load_chalk_recovery()
        assert rec is not None, 'load_chalk_recovery() returned None'
        doc, _cam, assets = rec
        assert assets.get('img-1') == b'\x89PNG\r\n\x1a\nfake', 'Image asset missing from recovery'
        assert not default_recovery_path().exists(), 'JSON recovery file should be cleared'
    else:
        path = default_recovery_path()
        assert path.exists(), f'Expected recovery file at {path}'
        rec = load_recovery()
        assert rec is not None, 'load_recovery() returned None'
        doc, _cam = rec
        assert not default_chalk_recovery_path().exists(), '.chalk recovery file should be cleared'

    recovered = doc.get_shape(shape.id)
    assert recovered is not None, f'Shape {shape.id} missing from recovery document'
    assert recovered.text == 'Saved Me', f'Unexpected text: {recovered.text!r}'
finally:
    if getattr(win, '_autosave_id', 0):
        GLib.source_remove(win._autosave_id)
        win._autosave_id = 0
    win._clear_all_recovery()
    win.destroy()
"""


def _find_gresource() -> Path | None:
    for cand in _GRESOURCE_CANDIDATES:
        if cand.is_file():
            return cand
    return None


def _run_autosave_case(mode: str) -> subprocess.CompletedProcess:
    gresource = _find_gresource()
    if gresource is None:
        raise FileNotFoundError(
            f'Could not find compiled chalkboard.gresource in {_GRESOURCE_CANDIDATES}'
        )
    with tempfile.TemporaryDirectory() as xdg_data:
        env = os.environ.copy()
        env['XDG_DATA_HOME'] = xdg_data
        env['APPDATA'] = xdg_data
        env['PYTHONPATH'] = str(_SRC_DIR)
        cmd = [sys.executable, '-c', _HELPER, str(gresource), mode]
        xvfb_run = shutil.which('xvfb-run')
        if xvfb_run:
            cmd = [xvfb_run, '-a', *cmd]
        return subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=20)


class TestWindowAutosaveBehaviour(unittest.TestCase):
    def test_autosave_writes_json_recovery_without_assets(self):
        proc = _run_autosave_case('json')
        self.assertEqual(
            proc.returncode,
            0,
            f'autosave (json) failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}',
        )

    def test_autosave_writes_chalk_recovery_with_assets(self):
        proc = _run_autosave_case('chalk')
        self.assertEqual(
            proc.returncode,
            0,
            f'autosave (chalk) failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}',
        )


if __name__ == '__main__':
    unittest.main()
