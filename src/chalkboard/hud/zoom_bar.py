# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact floating zoom control bar widget."""

from gi.repository import Gtk


class ZoomBar(Gtk.Box):
    """Bottom-left floating pill with zoom out, reset percentage, and zoom in."""

    def __init__(self, canvas, **kwargs):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0, **kwargs)
        self._canvas = canvas
        self.add_css_class('linked')
        self.add_css_class('card')
        self.set_halign(Gtk.Align.START)
        self.set_valign(Gtk.Align.END)
        self.set_margin_start(14)
        self.set_margin_bottom(14)

        self._out_btn = Gtk.Button.new_from_icon_name('zoom-out-symbolic')
        self._out_btn.set_tooltip_text('Zoom Out (Ctrl+-)')
        self._out_btn.connect('clicked', lambda *_: self._canvas.zoom_out())

        self._reset_btn = Gtk.Button.new_with_label('100%')
        self._reset_btn.add_css_class('numeric')
        self._reset_btn.set_tooltip_text('Reset View (Ctrl+0)')
        self._reset_btn.set_size_request(58, -1)
        self._reset_btn.connect('clicked', lambda *_: self._canvas.reset_view())

        self._in_btn = Gtk.Button.new_from_icon_name('zoom-in-symbolic')
        self._in_btn.set_tooltip_text('Zoom In (Ctrl+=)')
        self._in_btn.connect('clicked', lambda *_: self._canvas.zoom_in())

        self.append(self._out_btn)
        self.append(self._reset_btn)
        self.append(self._in_btn)

        self._canvas.connect('camera-changed', self._on_camera_changed)
        self._on_camera_changed(self._canvas)

    def _on_camera_changed(self, _canvas) -> None:
        pct = round(self._canvas.camera.zoom * 100)
        self._reset_btn.set_label(f'{pct}%')
