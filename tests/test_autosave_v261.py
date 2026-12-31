# SPDX-License-Identifier: GPL-3.0-or-later
"""Behavioural regression tests for ChalkboardWindow._on_autosave()."""

import dataclasses
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from chalkboard.core.document import Document
from chalkboard.core.shape import Shape, ShapeType, new_shape
from chalkboard.core.style import StrokeStyle, Style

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


class TestSnapshotCloning(unittest.TestCase):
    def test_clone_copies_every_dataclass_field_distinct_from_default(self):
        # Populate every Style field with a non-default value.
        style_kwargs = {
            'stroke': '#3584e4',
            'fill': '#a5d8ff',
            'stroke_width': 5.5,
            'opacity': 0.65,
            'stroke_style': StrokeStyle.DASHED,
            'rough': True,
        }
        self.assertEqual(
            set(style_kwargs.keys()),
            {f.name for f in dataclasses.fields(Style)},
            'Update style_kwargs when adding a field to Style',
        )
        style = Style(**style_kwargs)

        # Populate every Shape field with a non-default value.
        shape_kwargs = {
            'id': 'shape-test-id',
            'type': ShapeType.ARROW,
            'x': 11.0,
            'y': 22.0,
            'width': 130.0,
            'height': 45.0,
            'style': style,
            'rotation': 0.42,
            'z_index': 'a0',
            'curve_offset': 18.5,
            'points': [(1.0, 2.0), (3.0, 4.0)],
            'pressures': [0.2, 0.9],
            'is_highlighter': True,
            'text': 'Hello नमस्ते',
            'font_size': 24.0,
            'font_family': 'mono',
            'text_align': 'right',
            'start_arrow': 'dot',
            'end_arrow': 'arrow',
            'start_binding': 'src-id',
            'end_binding': 'dst-id',
            'start_anchor': (0.25, 0.75),
            'end_anchor': (0.8, 0.2),
            'group_id': 'grp-1',
            'locked': True,
            'asset_id': 'asset-abc',
            'table_title': 'users',
            'table_columns': [{'name': 'id', 'type': 'UUID', 'key': 'PK'}],
            'seed': 123456789,
        }
        self.assertEqual(
            set(shape_kwargs.keys()),
            {f.name for f in dataclasses.fields(Shape)},
            'Update shape_kwargs when adding a field to Shape',
        )
        orig_shape = Shape(**shape_kwargs)

        doc_kwargs = {
            'name': 'Board Alpha',
            'shapes': [orig_shape],
            'id': 'doc-test-id',
        }
        self.assertEqual(
            set(doc_kwargs.keys()),
            {f.name for f in dataclasses.fields(Document)},
            'Update doc_kwargs when adding a field to Document',
        )
        orig_doc = Document(**doc_kwargs)
        snap_doc = orig_doc.clone()

        self.assertEqual(snap_doc.name, orig_doc.name)
        self.assertEqual(snap_doc.id, orig_doc.id)
        self.assertEqual(len(snap_doc.shapes), 1)
        snap_shape = snap_doc.shapes[0]
        for f in dataclasses.fields(Shape):
            self.assertEqual(
                getattr(snap_shape, f.name),
                getattr(orig_shape, f.name),
                f'Shape field {f.name!r} was not preserved by clone(new_id=False)',
            )
        for f in dataclasses.fields(Style):
            self.assertEqual(
                getattr(snap_shape.style, f.name),
                getattr(orig_shape.style, f.name),
                f'Style field {f.name!r} was not preserved by Style.copy()',
            )

    def test_mutating_original_never_changes_snapshot(self):
        orig_shape = new_shape(
            ShapeType.FREEHAND,
            10.0,
            20.0,
            points=[(0.0, 0.0), (5.0, 10.0)],
            pressures=[0.3, 0.8],
            style=Style(stroke='#3584e4', fill='#fff3a0', stroke_width=3.0, rough=True),
            start_binding='a',
            end_binding='b',
            start_anchor=(0.1, 0.9),
            end_anchor=(0.9, 0.1),
            table_title='users',
            table_columns=[{'name': 'id', 'type': 'UUID', 'key': 'PK'}],
            text='Initial',
        )
        orig_doc = Document(name='Original', shapes=[orig_shape])
        snap_doc = orig_doc.clone()
        snap_shape = snap_doc.shapes[0]

        self.assertIsNot(snap_doc.shapes, orig_doc.shapes)
        self.assertIsNot(snap_shape, orig_shape)
        self.assertIsNot(snap_shape.style, orig_shape.style)
        self.assertIsNot(snap_shape.points, orig_shape.points)
        self.assertIsNot(snap_shape.pressures, orig_shape.pressures)
        self.assertIsNot(snap_shape.start_anchor, orig_shape.start_anchor)
        self.assertIsNot(snap_shape.end_anchor, orig_shape.end_anchor)
        self.assertIsNot(snap_shape.table_columns, orig_shape.table_columns)
        self.assertIsNot(snap_shape.table_columns[0], orig_shape.table_columns[0])

        # Mutate original in every mutable dimension
        orig_doc.name = 'Mutated'
        orig_shape.x = 999.0
        orig_shape.text = 'Changed'
        orig_shape.style.stroke = '#e01b24'
        orig_shape.style.rough = False
        orig_shape.points.append((50.0, 60.0))
        orig_shape.pressures.append(1.0)
        orig_shape.table_title = 'orders'
        orig_shape.table_columns[0]['name'] = 'mutated_id'
        orig_shape.table_columns.append({'name': 'extra', 'type': 'INT', 'key': ''})
        orig_shape.start_binding = 'z'
        orig_shape.start_anchor = (0.5, 0.5)
        orig_doc.shapes.append(new_shape(ShapeType.RECTANGLE, 0, 0, 10, 10))

        self.assertEqual(snap_doc.name, 'Original')
        self.assertEqual(len(snap_doc.shapes), 1)
        self.assertEqual(snap_shape.x, 10.0)
        self.assertEqual(snap_shape.text, 'Initial')
        self.assertEqual(snap_shape.style.stroke, '#3584e4')
        self.assertTrue(snap_shape.style.rough)
        self.assertEqual(snap_shape.points, [(0.0, 0.0), (5.0, 10.0)])
        self.assertEqual(snap_shape.pressures, [0.3, 0.8])
        self.assertEqual(snap_shape.table_title, 'users')
        self.assertEqual(snap_shape.table_columns, [{'name': 'id', 'type': 'UUID', 'key': 'PK'}])
        self.assertEqual(snap_shape.start_binding, 'a')
        self.assertEqual(snap_shape.start_anchor, (0.1, 0.9))


_DEFER_HELPER = r"""
import os
import sys
import threading
import time

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gio

gresource_path = sys.argv[1]
mode = sys.argv[2]  # 'gesture', 'text_existing', 'text_new'

res = Gio.Resource.load(gresource_path)
res._register()

from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.io.json import default_recovery_path, load_recovery
from chalkboard.window import AUTOSAVE_MAX_DEFER_SECONDS, ChalkboardWindow

app = Adw.Application(application_id='me.yashgaurkar.Chalkboard.AutosaveDeferTest')
app.register(None)
win = ChalkboardWindow(application=app)
try:
    def _wait_worker():
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            workers = [t for t in threading.enumerate() if t.name == 'chalkboard-autosave']
            if not workers:
                return
            for t in workers:
                t.join(timeout=0.5)
            time.sleep(0.01)

    shape = new_shape(ShapeType.RECTANGLE, 10, 20, 140, 80, text='Before Edit')
    win.canvas.document.add_shape(shape)
    win._dirty = True
    win._clear_all_recovery()

    if mode == 'gesture':
        win.canvas._interaction = 'move'
        win._on_autosave()
        _wait_worker()
        assert not default_recovery_path().exists(), 'Should defer during active pointer gesture'
        assert win._autosave_first_deferred is not None
        assert win._autosave_retry_id != 0
        # Once gesture ends, autosave proceeds normally
        win.canvas._interaction = None
        win._on_autosave()
        _wait_worker()
        rec = load_recovery()
        assert rec is not None, 'Should save once gesture ends'
        assert win._autosave_first_deferred is None
        assert win._autosave_retry_id == 0
    elif mode == 'text_existing':
        win.canvas.emit('text-edit-requested', shape.id, 20.0, 30.0)
        assert win._text_editor.is_open
        win._text_editor._view.get_buffer().set_text('Live Uncommitted')
        # Initially defers
        win._on_autosave()
        _wait_worker()
        assert not default_recovery_path().exists(), 'Should defer during active text edit'
        # After max defer window, forces save WITH uncommitted text while keeping editor open
        win._autosave_first_deferred = time.monotonic() - (AUTOSAVE_MAX_DEFER_SECONDS + 1.0)
        win._on_autosave()
        _wait_worker()
        assert win._text_editor.is_open, 'Forced autosave must not close active text editor'
        assert win.canvas.document.get_shape(shape.id).text == 'Before Edit', 'Live shape must not be mutated'
        rec = load_recovery()
        assert rec is not None, 'Forced autosave should write recovery file'
        doc, _cam = rec
        assert doc.get_shape(shape.id).text == 'Live Uncommitted'
    elif mode == 'text_new':
        win._dirty = False
        win.canvas.emit('text-edit-requested', '', 88.0, 99.0)
        assert win._text_editor.is_open
        win._text_editor._view.get_buffer().set_text('Brand New Text')
        win._on_autosave()
        _wait_worker()
        assert not default_recovery_path().exists(), 'Should defer new text edit first'
        win._autosave_first_deferred = time.monotonic() - (AUTOSAVE_MAX_DEFER_SECONDS + 1.0)
        win._on_autosave()
        _wait_worker()
        rec = load_recovery()
        assert rec is not None, 'Forced autosave should save uncommitted new text shape'
        doc, _cam = rec
        texts = [s.text for s in doc.shapes if s.type == ShapeType.TEXT]
        assert 'Brand New Text' in texts, f'Missing brand-new uncommitted text in {texts}'
finally:
    win._cancel_autosave_retry()
    if getattr(win, '_autosave_id', 0):
        GLib.source_remove(win._autosave_id)
        win._autosave_id = 0
    if win._text_editor.is_open:
        win._text_editor.close(commit=False)
    win._clear_all_recovery()
    win.destroy()
"""


def _run_defer_case(mode: str) -> subprocess.CompletedProcess:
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
        cmd = [sys.executable, '-c', _DEFER_HELPER, str(gresource), mode]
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

    def test_autosave_defers_during_pointer_gesture(self):
        proc = _run_defer_case('gesture')
        self.assertEqual(proc.returncode, 0, f'{proc.stdout}\n{proc.stderr}')

    def test_autosave_defers_then_forces_with_uncommitted_existing_text(self):
        proc = _run_defer_case('text_existing')
        self.assertEqual(proc.returncode, 0, f'{proc.stdout}\n{proc.stderr}')

    def test_autosave_defers_then_forces_with_uncommitted_new_text(self):
        proc = _run_defer_case('text_new')
        self.assertEqual(proc.returncode, 0, f'{proc.stdout}\n{proc.stderr}')


if __name__ == '__main__':
    unittest.main()
