# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact floating zoom and view navigation pill widget."""

from gi.repository import Gtk

from ..platform import format_shortcut


def _menu_row(label: str, accel: str) -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
    lbl = Gtk.Label(label=label, xalign=0.0, hexpand=True)
    hint = Gtk.Label(label=accel, xalign=1.0)
    hint.add_css_class('dim-label')
    hint.add_css_class('caption')
    row.append(lbl)
    row.append(hint)
    return row


class ZoomBar(Gtk.Box):
    """Bottom-left floating pill with zoom controls and quick-view popover."""

    def __init__(self, canvas, **kwargs):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=1, **kwargs)
        self._canvas = canvas
        self.add_css_class('chalkboard-dock')
        self.add_css_class('chalkboard-zoom-bar')
        self.set_halign(Gtk.Align.START)
        self.set_valign(Gtk.Align.END)
        self.set_margin_start(14)
        self.set_margin_bottom(14)

        self._out_btn = Gtk.Button.new_from_icon_name('zoom-out-symbolic')
        self._out_btn.add_css_class('chalkboard-dock-btn')
        self._out_btn.set_tooltip_text(f"Zoom Out ({format_shortcut('-')})")
        self._out_btn.update_property([Gtk.AccessibleProperty.LABEL], ['Zoom Out'])
        self._out_btn.set_focus_on_click(False)
        self._out_btn.connect('clicked', lambda *_: self._canvas.zoom_out())

        self._menu_btn = Gtk.MenuButton()
        self._menu_btn.add_css_class('chalkboard-dock-btn')
        self._menu_btn.add_css_class('chalkboard-zoom-btn')
        self._menu_btn.add_css_class('numeric')
        self._menu_btn.set_tooltip_text(f"Zoom & View Options ({format_shortcut('0')} to reset)")
        self._menu_btn.set_size_request(58, -1)
        self._menu_btn.set_direction(Gtk.ArrowType.UP)
        self._menu_btn.set_focus_on_click(False)
        self._pct_label = Gtk.Label(label='100%')
        self._menu_btn.set_child(self._pct_label)

        popover = Gtk.Popover()
        popover.set_has_arrow(True)
        pop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        pop_box.set_margin_start(6)
        pop_box.set_margin_end(6)
        pop_box.set_margin_top(6)
        pop_box.set_margin_bottom(6)
        pop_box.set_size_request(210, -1)

        def _add_item(label: str, accel: str, callback) -> Gtk.Button:
            btn = Gtk.Button()
            btn.add_css_class('flat')
            btn.add_css_class('chalkboard-pop-item')
            btn.set_child(_menu_row(label, accel))
            btn.connect('clicked', lambda *_: (popover.popdown(), callback()))
            pop_box.append(btn)
            return btn

        _add_item('Zoom In', format_shortcut('='), self._canvas.zoom_in)
        _add_item('Zoom Out', format_shortcut('-'), self._canvas.zoom_out)
        _add_item('Reset to 100%', format_shortcut('0'), self._canvas.reset_view)

        pop_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        pop_sep.set_margin_top(4)
        pop_sep.set_margin_bottom(4)
        pop_box.append(pop_sep)

        self._fit_btn = _add_item('Zoom to Fit', format_shortcut('1'), self._canvas.zoom_to_fit)
        self._sel_btn = _add_item('Zoom to Selection', format_shortcut('2'), self._canvas.zoom_to_selection)

        popover.set_child(pop_box)
        self._menu_btn.set_popover(popover)
        popover.connect('show', lambda *_: self._sync_popover_sensitivity())

        self._in_btn = Gtk.Button.new_from_icon_name('zoom-in-symbolic')
        self._in_btn.add_css_class('chalkboard-dock-btn')
        self._in_btn.set_tooltip_text(f"Zoom In ({format_shortcut('=')})")
        self._in_btn.update_property([Gtk.AccessibleProperty.LABEL], ['Zoom In'])
        self._in_btn.set_focus_on_click(False)
        self._in_btn.connect('clicked', lambda *_: self._canvas.zoom_in())

        self.append(self._out_btn)
        self.append(self._menu_btn)
        self.append(self._in_btn)

        self._canvas.connect('camera-changed', self._on_camera_changed)
        self._on_camera_changed(self._canvas)

    def _sync_popover_sensitivity(self) -> None:
        self._fit_btn.set_sensitive(bool(self._canvas.document.shapes))
        self._sel_btn.set_sensitive(bool(self._canvas.selected_ids))

    def _on_camera_changed(self, _canvas) -> None:
        pct = round(self._canvas.camera.zoom * 100)
        self._pct_label.set_label(f'{pct}%')
        self._menu_btn.update_property([Gtk.AccessibleProperty.LABEL], [f'Zoom {pct}%'])
