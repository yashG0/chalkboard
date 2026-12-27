# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Libadwaita Preferences dialog for theme, canvas, page, and shape settings."""

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gtk

from ..core.style import DEFAULT_PAGE_PRESET, PAGE_PRESETS
from ..io.json import (
    DEFAULT_CORNER_RADIUS,
    MAX_CORNER_RADIUS,
    MIN_CORNER_RADIUS,
    clamp_corner_radius,
)

_SCHEME_OPTIONS: tuple[tuple[str, str], ...] = (
    ('default', 'Follow System'),
    ('light', 'Light'),
    ('dark', 'Dark'),
)

_BG_OPTIONS: tuple[tuple[str, str], ...] = (
    ('grid', 'Grid'),
    ('dots', 'Dots'),
    ('none', 'Solid (No Grid)'),
)


def show_preferences_dialog(
    parent: Adw.ApplicationWindow,
    *,
    color_scheme: str,
    background_style: str,
    show_origin_axes: bool,
    corner_radius: int = DEFAULT_CORNER_RADIUS,
    page_mode: bool = False,
    page_preset: str = DEFAULT_PAGE_PRESET,
    on_change,
) -> Adw.PreferencesDialog:
    """Present the Chalkboard Preferences dialog and apply changes live."""
    dialog = Adw.PreferencesDialog(title='Preferences')
    page = Adw.PreferencesPage(title='Appearance', icon_name='preferences-desktop-appearance-symbolic')
    dialog.add(page)

    theme_group = Adw.PreferencesGroup(title='Theme')
    scheme_row = Adw.ComboRow(title='Color Scheme', subtitle='Choose light, dark, or follow the system')
    scheme_row.set_model(Gtk.StringList.new([label for _k, label in _SCHEME_OPTIONS]))
    scheme_keys = [k for k, _label in _SCHEME_OPTIONS]
    scheme_row.set_selected(scheme_keys.index(color_scheme) if color_scheme in scheme_keys else 0)
    theme_group.add(scheme_row)
    page.add(theme_group)

    bg_group = Adw.PreferencesGroup(title='Canvas Background')
    bg_row = Adw.ComboRow(title='Background Style', subtitle='Show grid lines, dots, or a plain solid surface')
    bg_row.set_model(Gtk.StringList.new([label for _k, label in _BG_OPTIONS]))
    bg_keys = [k for k, _label in _BG_OPTIONS]
    bg_row.set_selected(bg_keys.index(background_style) if background_style in bg_keys else 0)
    bg_group.add(bg_row)

    axes_row = Adw.SwitchRow(title='Show Origin Axes', subtitle='Display subtle center lines at x = 0 and y = 0')
    axes_row.set_active(bool(show_origin_axes))
    bg_group.add(axes_row)
    page.add(bg_group)

    page_group = Adw.PreferencesGroup(title='Page Frame')
    page_mode_row = Adw.SwitchRow(
        title='Enable Page Boundary',
        subtitle='Show a subtle visual page frame without restricting the infinite canvas',
    )
    page_mode_row.set_active(bool(page_mode))
    page_group.add(page_mode_row)

    preset_keys = list(PAGE_PRESETS.keys())
    preset_labels = [PAGE_PRESETS[k][0] for k in preset_keys]
    page_size_row = Adw.ComboRow(title='Page Size', subtitle='Centered around the canvas origin')
    page_size_row.set_model(Gtk.StringList.new(preset_labels))
    page_size_row.set_selected(preset_keys.index(page_preset) if page_preset in preset_keys else 0)
    page_size_row.set_sensitive(bool(page_mode))
    page_group.add(page_size_row)
    page.add(page_group)

    shapes_group = Adw.PreferencesGroup(title='Shapes')
    radius_row = Adw.SpinRow.new_with_range(MIN_CORNER_RADIUS, MAX_CORNER_RADIUS, 1)
    radius_row.set_title('Corner Radius')
    radius_row.set_subtitle(
        f'Roundness for rectangles, diamonds, notes, and frames ({MIN_CORNER_RADIUS}–{MAX_CORNER_RADIUS} px)'
    )
    radius_row.set_digits(0)
    radius_row.set_snap_to_ticks(True)
    radius_row.set_numeric(True)
    radius_row.set_value(clamp_corner_radius(corner_radius))
    shapes_group.add(radius_row)
    page.add(shapes_group)

    def _emit() -> None:
        enabled = bool(page_mode_row.get_active())
        page_size_row.set_sensitive(enabled)
        on_change(
            color_scheme=scheme_keys[scheme_row.get_selected()],
            background_style=bg_keys[bg_row.get_selected()],
            show_origin_axes=bool(axes_row.get_active()),
            corner_radius=clamp_corner_radius(radius_row.get_value()),
            page_mode=enabled,
            page_preset=preset_keys[page_size_row.get_selected()],
        )

    scheme_row.connect('notify::selected', lambda *_: _emit())
    bg_row.connect('notify::selected', lambda *_: _emit())
    axes_row.connect('notify::active', lambda *_: _emit())
    page_mode_row.connect('notify::active', lambda *_: _emit())
    page_size_row.connect('notify::selected', lambda *_: _emit())
    radius_row.connect('notify::value', lambda *_: _emit())

    dialog.present(parent)
    return dialog
