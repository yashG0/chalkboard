# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal bottom-right floating status chip displaying selection and object counts."""

import gi

gi.require_version('Gtk', '4.0')
from gi.repository import Gtk

from ..platform import format_shortcut


class StatusPill(Gtk.Button):
    """Subtle bottom-right pill showing canvas shape count or selection count."""

    def __init__(self, canvas, **kwargs):
        super().__init__(**kwargs)
        self._canvas = canvas
        self.add_css_class('chalkboard-dock')
        self.add_css_class('chalkboard-status-pill')
        self.set_halign(Gtk.Align.END)
        self.set_valign(Gtk.Align.END)
        self.set_margin_end(14)
        self.set_margin_bottom(14)
        self.set_focus_on_click(False)

        self._label = Gtk.Label(label='Empty')
        self._label.add_css_class('numeric')
        self.set_child(self._label)

        self.connect('clicked', self._on_clicked)
        self._canvas.connect('selection-changed', lambda *_: self.refresh())
        self._canvas.connect('history-changed', lambda *_: self.refresh())
        self.refresh()

    def _on_clicked(self, _btn) -> None:
        if self._canvas.selected_ids:
            self._canvas.zoom_to_selection()
        elif self._canvas.document.shapes:
            self._canvas.zoom_to_fit()

    def refresh(self) -> None:
        sel = len(self._canvas.selected_ids)
        total = len(self._canvas.document.shapes)
        if sel > 0:
            self._label.set_label(f'{sel} selected')
            self.add_css_class('is-selection')
            self.set_tooltip_text(f"Zoom to selection ({format_shortcut('2')})")
            self.set_sensitive(True)
        elif total > 0:
            noun = 'object' if total == 1 else 'objects'
            self._label.set_label(f'{total} {noun}')
            self.remove_css_class('is-selection')
            self.set_tooltip_text(f"Zoom to fit all objects ({format_shortcut('1')})")
            self.set_sensitive(True)
        else:
            self._label.set_label('Empty')
            self.remove_css_class('is-selection')
            self.set_tooltip_text('Canvas is empty')
            self.set_sensitive(False)
