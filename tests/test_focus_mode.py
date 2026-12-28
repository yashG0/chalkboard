# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for GTK4/Libadwaita Focus Mode and v2.6.x polish fixes."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from chalkboard.platform import format_shortcut

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC_DIR = _REPO_ROOT / 'src'
_GRESOURCE = _REPO_ROOT / 'builddir' / 'src' / 'chalkboard.gresource'

_HELPER = r"""
import sys
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, GLib

res = Gio.Resource.load(sys.argv[1])
res._register()

from chalkboard.core.shape import ShapeType, new_shape
from chalkboard.window import ChalkboardWindow

app = Adw.Application(application_id='me.yashgaurkar.Chalkboard.FocusModeTest')
app.register(None)
win = ChalkboardWindow(application=app)
try:
    # Default state: inspector button starts inactive, focus mode off
    assert not win._focus_mode
    assert win.toolbar_view.get_reveal_top_bars()
    assert not win.toolbar_view.get_extend_content_to_top_edge()
    assert win._toolbar.get_visible()
    assert win._zoom_bar.get_visible()
    assert win._status_pill.get_visible()
    assert not win.inspector_button.get_active()

    # Add a shape & show inspector so we verify Focus Mode hides it cleanly
    shape = new_shape(ShapeType.RECTANGLE, 10, 10, 120, 80)
    win.canvas.document.add_shape(shape)
    win.canvas.selected_ids = {shape.id}
    win._inspector_user_hidden = False
    win._inspector_user_shown = True
    win._on_context_changed()
    assert win._inspector.get_visible()

    # Enter Focus Mode via stateful action (same path as Ctrl+Shift+F / menu)
    win.lookup_action('focus-mode').change_state(GLib.Variant.new_boolean(True))
    assert win._focus_mode
    assert not win.toolbar_view.get_reveal_top_bars()
    assert win.toolbar_view.get_extend_content_to_top_edge()
    assert not win._toolbar.get_visible()
    assert not win._zoom_bar.get_visible()
    assert not win._status_pill.get_visible()
    assert not win._inspector.get_visible()
    assert win._focus_exit_revealer.get_reveal_child(), 'Top exit pill must show on enter for at least 2 s'
    assert not win.toast_overlay.has_css_class('chalkboard-toolbar-visible')

    # Moving mouse down or leaving immediately must NOT hide the pill during the 2 s hold
    win._on_overlay_pointer_motion(None, 200.0, 180.0)
    assert win._focus_exit_revealer.get_reveal_child()
    win._on_overlay_pointer_leave(None)
    assert win._focus_exit_revealer.get_reveal_child()

    # After hold elapses while pointer is away, timeout hides the pill
    win._focus_exit_hold_until = 0.0
    win._on_focus_exit_hide_timeout()
    assert not win._focus_exit_revealer.get_reveal_child()
    assert not win.toast_overlay.has_css_class('chalkboard-toolbar-visible')

    # Resizing across compact breakpoint must NOT leak status pill in Focus Mode
    win._set_compact_layout(True)
    win._set_compact_layout(False)
    assert not win._status_pill.get_visible(), 'StatusPill leaked during resize in Focus Mode'

    # Active canvas drag near top edge must not pop up the exit button
    win.canvas._interaction = object()
    win._on_overlay_pointer_motion(None, 200.0, 8.0)
    assert not win._focus_exit_revealer.get_reveal_child()
    assert not win.toast_overlay.has_css_class('chalkboard-toolbar-visible')
    win.canvas._interaction = None

    # Icon-only exit button (no wide text label)
    exit_btn = win._focus_exit_revealer.get_child()
    assert exit_btn.get_icon_name() == 'view-restore-symbolic'
    assert exit_btn.get_label() in (None, '')

    # Hovering near top canvas area (y=24) must NOT trigger the exit icon; only touching edge (y<=10)
    win._focus_exit_hold_until = 0.0
    win._on_focus_exit_hide_timeout()
    assert not win._focus_exit_revealer.get_reveal_child()
    win._on_overlay_pointer_motion(None, 200.0, 24.0)
    assert not win._focus_exit_revealer.get_reveal_child(), 'Must not pop up until pointer touches top edge'

    # Touching top edge reveals icon button and holds for 2 s even if mouse moves away
    win._on_overlay_pointer_motion(None, 200.0, 4.0)
    assert win._focus_exit_revealer.get_reveal_child()
    win._on_overlay_pointer_motion(None, 200.0, 180.0)
    assert win._focus_exit_revealer.get_reveal_child(), 'Icon must stay visible during 2 s hold'
    # Still stays open if pointer remains at top edge when hold ends
    win._on_overlay_pointer_motion(None, 200.0, 4.0)
    win._focus_exit_hold_until = 0.0
    win._on_focus_exit_hide_timeout()
    assert win._focus_exit_revealer.get_reveal_child(), 'Icon must stay visible while hovered'
    # Moving away after hold has ended hides it immediately
    win._on_overlay_pointer_motion(None, 200.0, 180.0)
    assert not win._focus_exit_revealer.get_reveal_child()
    assert not win.toast_overlay.has_css_class('chalkboard-toolbar-visible')
    # Leaving after hold has ended hides it immediately
    win._on_overlay_pointer_motion(None, 200.0, 4.0)
    win._focus_exit_hold_until = 0.0
    win._on_overlay_pointer_leave(None)
    assert not win._focus_exit_revealer.get_reveal_child()
    assert not win.toast_overlay.has_css_class('chalkboard-toolbar-visible')

    # Escape exits Focus Mode cleanly and restores chrome
    win._on_escape_pressed()
    assert not win._focus_mode
    assert win.toolbar_view.get_reveal_top_bars()
    assert not win.toolbar_view.get_extend_content_to_top_edge()
    assert win._toolbar.get_visible()
    assert win._zoom_bar.get_visible()
    assert win._status_pill.get_visible()
    assert win._inspector.get_visible()
    assert not win.lookup_action('focus-mode').get_state().get_boolean()
    assert win.toast_overlay.has_css_class('chalkboard-toolbar-visible')

    # Escape priority: hides visible inspector before exiting Focus Mode
    win.set_focus_mode(True)
    win._inspector_user_hidden = False
    win._inspector.set_visible(True)
    win._on_escape_pressed()
    assert not win._inspector.get_visible()
    assert win._focus_mode, 'First Escape should hide inspector before exiting Focus Mode'
    win._on_escape_pressed()
    assert not win._focus_mode

    # Compact layout respected after exiting Focus Mode
    win.set_focus_mode(True)
    win._set_compact_layout(True)
    win.set_focus_mode(False)
    assert not win._status_pill.get_visible()
    win._set_compact_layout(False)
    assert win._status_pill.get_visible()

    # Clearing recovery resets deferred autosave timer state
    win._autosave_first_deferred = 123.0
    win._autosave_retry_id = GLib.timeout_add_seconds(30, lambda: False)
    win._clear_all_recovery()
    assert win._autosave_first_deferred is None
    assert win._autosave_retry_id == 0

    # StatusPill shortcut tooltip uses platform helper
    src_pill = open(sys.argv[2], encoding='utf-8').read()
    assert 'Ctrl+1' not in src_pill and 'Ctrl+2' not in src_pill
    assert "format_shortcut('1')" in src_pill and "format_shortcut('2')" in src_pill
finally:
    win._cancel_autosave_retry()
    if getattr(win, '_autosave_id', 0):
        GLib.source_remove(win._autosave_id)
        win._autosave_id = 0
    win.destroy()
"""


class TestFocusModeAndPolish(unittest.TestCase):
    def test_focus_mode_chrome_hover_escape_and_bugfixes(self):
        self.assertTrue(_GRESOURCE.is_file(), f'Missing compiled gresource: {_GRESOURCE}')
        with tempfile.TemporaryDirectory() as xdg:
            env = os.environ.copy()
            env['XDG_DATA_HOME'] = xdg
            env['APPDATA'] = xdg
            env['PYTHONPATH'] = str(_SRC_DIR)
            pill_path = _SRC_DIR / 'chalkboard' / 'hud' / 'status_pill.py'
            cmd = [sys.executable, '-c', _HELPER, str(_GRESOURCE), str(pill_path)]
            xvfb = shutil.which('xvfb-run')
            if xvfb:
                cmd = [xvfb, '-a', *cmd]
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual(proc.returncode, 0, f'STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}')

    def test_focus_mode_shortcut_formatting(self):
        self.assertEqual(format_shortcut('F', shift=True, sys_platform='linux'), 'Ctrl+Shift+F')
        self.assertEqual(format_shortcut('F', shift=True, sys_platform='darwin'), '⇧⌘F')


if __name__ == '__main__':
    unittest.main()
