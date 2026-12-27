# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests ensuring Ctrl+Q / Cmd+Q routes through window close-request."""

import os
from pathlib import Path
import subprocess
import sys
import unittest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC_DIR = _REPO_ROOT / 'src'
_GRESOURCE = _REPO_ROOT / 'builddir' / 'src' / 'chalkboard.gresource'

_HELPER = r"""
import sys
from unittest.mock import MagicMock, patch

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gio

res = Gio.Resource.load(sys.argv[1])
res._register()

from chalkboard.app import ChalkboardApplication
from chalkboard.window import ChalkboardWindow

# 1. on_quit_action closes open windows instead of calling app.quit() directly
app = MagicMock(spec=ChalkboardApplication)
win1 = MagicMock()
win2 = MagicMock()
app.get_windows.return_value = [win1, win2]
ChalkboardApplication.on_quit_action(app)
win1.close.assert_called_once_with()
win2.close.assert_called_once_with()
app.quit.assert_not_called()

# 2. on_quit_action quits immediately when no windows are open
app2 = MagicMock(spec=ChalkboardApplication)
app2.get_windows.return_value = []
ChalkboardApplication.on_quit_action(app2)
app2.quit.assert_called_once_with()

# 3. Dirty window close-request prompts once and deduplicates repeated Ctrl+Q
win = MagicMock(spec=ChalkboardWindow)
win._allow_close = False
win._dirty = True
win._discard_dialog_open = False
canvas = MagicMock()
canvas.document.name = 'Untitled Board'
win.canvas = canvas
win._confirm_discard.side_effect = lambda cb: ChalkboardWindow._confirm_discard(win, cb)

with patch('chalkboard.window.Adw.AlertDialog') as alert_cls:
    dialog = MagicMock()
    alert_cls.new.return_value = dialog

    blocked = ChalkboardWindow._on_close_request(win, win)
    assert blocked is True
    assert win._discard_dialog_open is True
    alert_cls.new.assert_called_once()
    dialog.present.assert_called_once_with(win)

    blocked_again = ChalkboardWindow._on_close_request(win, win)
    assert blocked_again is True
    alert_cls.new.assert_called_once()

print('OK')
"""


class TestQuitPromptsUnsavedChanges(unittest.TestCase):
    def test_quit_action_and_close_request_prompt_unsaved_changes(self):
        self.assertTrue(_GRESOURCE.is_file(), f'Missing compiled gresource: {_GRESOURCE}')
        env = os.environ.copy()
        env['PYTHONPATH'] = str(_SRC_DIR)
        proc = subprocess.run(
            [sys.executable, '-c', _HELPER, str(_GRESOURCE)],
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f'quit regression test failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}',
        )


if __name__ == '__main__':
    unittest.main()
