# SPDX-License-Identifier: GPL-3.0-or-later
"""GUI regression tests for double-click text editing and drag ordering."""

import ctypes
import ctypes.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

try:
    import gi

    gi.require_version('Gtk', '4.0')
    gi.require_version('Adw', '1')
    from gi.repository import Adw, Gtk

    _HAS_GTK = True
except Exception:
    _HAS_GTK = False

_REPO_ROOT = Path(__file__).resolve().parent.parent
_GRESOURCE_CANDIDATES = (
    _REPO_ROOT / 'builddir' / 'src' / 'chalkboard.gresource',
)

_XVFB_HELPER = r"""
import ctypes
import ctypes.util
import json
import os
import sys
import time

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gio, Gtk

gresource_path = sys.argv[1]
scenario = sys.argv[2]
result_path = sys.argv[3]

x11 = ctypes.CDLL(ctypes.util.find_library('X11'))
xtst = ctypes.CDLL(ctypes.util.find_library('Xtst'))

x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
x11.XOpenDisplay.restype = ctypes.c_void_p
x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
x11.XFlush.argtypes = [ctypes.c_void_p]
x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
x11.XKeysymToKeycode.restype = ctypes.c_uint
xtst.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
xtst.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]

dpy = x11.XOpenDisplay(None)
assert dpy, 'Failed to open Xvfb display'

def pump(ms=80):
    ctx = GLib.MainContext.default()
    deadline = time.monotonic() + ms / 1000.0
    while time.monotonic() < deadline:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.005)

def move(x, y):
    xtst.XTestFakeMotionEvent(dpy, -1, int(x), int(y), 0)
    x11.XFlush(dpy)
    pump(25)

def click_at(x, y, button=1):
    move(x, y)
    xtst.XTestFakeButtonEvent(dpy, button, 1, 0)
    x11.XFlush(dpy)
    pump(20)
    xtst.XTestFakeButtonEvent(dpy, button, 0, 0)
    x11.XFlush(dpy)
    pump(35)

def double_click_at(x, y):
    click_at(x, y)
    click_at(x, y)
    pump(120)

def drag(x1, y1, x2, y2, steps=8):
    move(x1, y1)
    xtst.XTestFakeButtonEvent(dpy, 1, 1, 0)
    x11.XFlush(dpy)
    pump(30)
    for i in range(1, steps + 1):
        nx = x1 + (x2 - x1) * (i / steps)
        ny = y1 + (y2 - y1) * (i / steps)
        move(nx, ny)
    xtst.XTestFakeButtonEvent(dpy, 1, 0, 0)
    x11.XFlush(dpy)
    pump(80)

def press_keysym(keysym):
    kc = x11.XKeysymToKeycode(dpy, keysym)
    assert kc, f'No keycode for keysym {keysym:#x}'
    xtst.XTestFakeKeyEvent(dpy, kc, 1, 0)
    x11.XFlush(dpy)
    pump(20)
    xtst.XTestFakeKeyEvent(dpy, kc, 0, 0)
    x11.XFlush(dpy)
    pump(60)

Adw.init()
res = Gio.Resource.load(gresource_path)
res._register()

from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.window import ChalkboardWindow

app = Adw.Application(application_id='me.yashgaurkar.ChalkboardGuiTest')
out = {}

def on_activate(a):
    win = ChalkboardWindow(application=a)
    win.set_default_size(800, 600)
    win.present()
    pump(250)

    rect = new_shape(ShapeType.RECTANGLE, -80.0, -50.0, 160.0, 100.0)
    win.canvas.document.add_shape(rect)
    win.canvas.queue_draw()
    pump(120)

    ok, bounds = win.canvas.compute_bounds(win)
    assert ok
    # Account for window top-left in root coordinates on Xvfb (unmanaged window at 0,0)
    cx = bounds.get_x() + bounds.get_width() / 2.0
    cy = bounds.get_y() + bounds.get_height() / 2.0
    orig_x, orig_y = win.canvas.document.get_shape(rect.id).x, win.canvas.document.get_shape(rect.id).y

    double_click_at(cx, cy)
    out['editor_opened'] = win._text_editor.is_open
    press_keysym(ord('a'))
    press_keysym(ord('b'))
    pump(80)

    if scenario == 'esc_then_drag':
        press_keysym(0xFF1B)  # XK_Escape
        pump(120)
        out['editor_closed_after_esc'] = not win._text_editor.is_open
        out['text_after_esc'] = win.canvas.document.get_shape(rect.id).text
        drag(cx, cy, cx + 100, cy + 60)
        moved = win.canvas.document.get_shape(rect.id)
        out['dx'] = moved.x - orig_x
        out['dy'] = moved.y - orig_y
    elif scenario == 'click_outside_commits':
        click_at(cx + 220, cy + 160)
        pump(120)
        out['editor_closed_first_click'] = not win._text_editor.is_open
        out['text_after_click'] = win.canvas.document.get_shape(rect.id).text

    win.close()
    a.quit()

app.connect('activate', on_activate)
app.run([])
x11.XCloseDisplay(dpy)
with open(result_path, 'w', encoding='utf-8') as fh:
    json.dump(out, fh)
"""


def _find_gresource() -> Path | None:
    for candidate in _GRESOURCE_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def _run_under_xvfb(scenario: str) -> dict:
    gresource = _find_gresource()
    if gresource is None:
        raise unittest.SkipTest('builddir/src/chalkboard.gresource not found')
    xvfb = shutil.which('Xvfb')
    if xvfb is None:
        raise unittest.SkipTest('Xvfb is not installed')
    if not (ctypes.util.find_library('X11') and ctypes.util.find_library('Xtst')):
        raise unittest.SkipTest('libX11/libXtst not available')

    display_num = 97 if scenario == 'esc_then_drag' else 98
    display = f':{display_num}'
    proc = subprocess.Popen(
        [xvfb, display, '-screen', '0', '1024x768x24', '-ac'],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        time.sleep(0.4)
        with tempfile.TemporaryDirectory() as tmpdir:
            result_path = os.path.join(tmpdir, 'result.json')
            env = os.environ.copy()
            env['DISPLAY'] = display
            env['GDK_BACKEND'] = 'x11'
            env.pop('WAYLAND_DISPLAY', None)
            src_dir = str(_REPO_ROOT / 'src')
            env['PYTHONPATH'] = f"{src_dir}:{env['PYTHONPATH']}" if env.get('PYTHONPATH') else src_dir
            completed = subprocess.run(
                [sys.executable, '-c', _XVFB_HELPER, str(gresource), scenario, result_path],
                env=env,
                timeout=15,
                capture_output=True,
                text=True,
            )
            if completed.returncode != 0:
                raise AssertionError(
                    f'Xvfb helper failed ({completed.returncode}):\n'
                    f'STDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}'
                )
            with open(result_path, encoding='utf-8') as fh:
                return json.load(fh)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


@unittest.skipUnless(_HAS_GTK, 'GTK4/Adw not available')
class TestDoubleClickAndDragOrdering(unittest.TestCase):
    def test_click_and_drag_gestures_are_grouped(self):
        from chalkboard.canvas.widget import ChalkboardCanvas

        Adw.init()
        canvas = ChalkboardCanvas()
        controllers = list(canvas.observe_controllers())
        clicks = [c for c in controllers if isinstance(c, Gtk.GestureClick)]
        drags = [c for c in controllers if isinstance(c, Gtk.GestureDrag)]
        self.assertEqual(len(clicks), 1)
        self.assertEqual(len(drags), 1)
        self.assertTrue(
            clicks[0].is_grouped_with(drags[0]),
            'drag.group(click) must be called after add_controller(drag)',
        )

    def test_double_click_type_esc_then_drag_moves_shape(self):
        result = _run_under_xvfb('esc_then_drag')
        self.assertTrue(result['editor_opened'])
        self.assertTrue(result['editor_closed_after_esc'])
        self.assertEqual(result['text_after_esc'], 'ab')
        self.assertGreater(abs(result['dx']), 50.0)
        self.assertGreater(abs(result['dy']), 30.0)

    def test_double_click_type_then_single_click_outside_commits(self):
        result = _run_under_xvfb('click_outside_commits')
        self.assertTrue(result['editor_opened'])
        self.assertTrue(result['editor_closed_first_click'])
        self.assertEqual(result['text_after_click'], 'ab')


if __name__ == '__main__':
    unittest.main()
