# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Libadwaita Preferences dialog for theme and canvas background settings."""

from gi.repository import Adw, Gtk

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

    def _emit() -> None:
        on_change(
            color_scheme=scheme_keys[scheme_row.get_selected()],
            background_style=bg_keys[bg_row.get_selected()],
            show_origin_axes=bool(axes_row.get_active()),
        )

    scheme_row.connect('notify::selected', lambda *_: _emit())
    bg_row.connect('notify::selected', lambda *_: _emit())
    axes_row.connect('notify::active', lambda *_: _emit())

    dialog.present(parent)
    return dialog
