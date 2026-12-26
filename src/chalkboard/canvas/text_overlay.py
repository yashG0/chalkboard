# SPDX-License-Identifier: GPL-3.0-or-later
"""Inline text editing overlay for canvas text annotations."""

from gi.repository import Gdk, Gtk


class TextEditorOverlay:
    """Manages an inline ``Gtk.Entry`` positioned inside a ``Gtk.Overlay``."""

    def __init__(self, overlay: Gtk.Overlay):
        self._overlay = overlay
        self._entry: Gtk.Entry | None = None
        self._on_commit = None

    def open(
        self,
        screen_x: float,
        screen_y: float,
        initial_text: str,
        on_commit,
    ) -> None:
        """Open the inline editor at ``(screen_x, screen_y)``."""
        self.close(commit=False)
        self._on_commit = on_commit

        entry = Gtk.Entry()
        entry.set_text(initial_text)
        entry.set_width_chars(max(12, len(initial_text) + 2))
        entry.set_halign(Gtk.Align.START)
        entry.set_valign(Gtk.Align.START)
        entry.set_margin_start(max(0, int(screen_x)))
        entry.set_margin_top(max(0, int(screen_y)))
        entry.set_placeholder_text('Type text…')

        entry.connect('activate', lambda *_: self.close(commit=True))

        key = Gtk.EventControllerKey.new()
        key.connect('key-pressed', self._on_key_pressed)
        entry.add_controller(key)

        focus = Gtk.EventControllerFocus.new()
        focus.connect('leave', lambda *_: self.close(commit=True))
        entry.add_controller(focus)

        self._entry = entry
        self._overlay.add_overlay(entry)
        entry.grab_focus()
        if initial_text:
            entry.select_region(0, -1)

    def _on_key_pressed(self, _ctrl, keyval: int, _keycode: int, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            self.close(commit=False)
            return True
        return False

    def close(self, *, commit: bool) -> None:
        if self._entry is None:
            return
        entry = self._entry
        callback = self._on_commit
        self._entry = None
        self._on_commit = None

        text = entry.get_text()
        self._overlay.remove_overlay(entry)
        if commit and callback is not None:
            callback(text)
