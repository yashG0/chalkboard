# app.py
#
# Copyright 2026 Yash Gaurkar
#
# SPDX-License-Identifier: GPL-3.0-or-later

from gettext import gettext as _
import logging
import os

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, Gdk, Gio, GLib, Gtk
from .canvas.fonts import ensure_bundled_fonts
from .config import APP_ID, APP_NAME, APP_VERSION, RESOURCE_BASE_PATH
from .hud.preferences_dialog import show_preferences_dialog
from .io.json import load_preferences, save_preferences
from .platform import primary_accel
from .window import ChalkboardWindow

_log = logging.getLogger(__name__)


class ChalkboardApplication(Adw.Application):
    """The main application singleton class."""

    def __init__(self, version: str = APP_VERSION, pkgdatadir: str | None = None):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_OPEN,
            resource_base_path=RESOURCE_BASE_PATH,
        )
        self._version = version
        self._pkgdatadir = pkgdatadir
        ensure_bundled_fonts(pkgdatadir)
        self._prefs = load_preferences()
        self.create_action('quit', self.on_quit_action, [primary_accel('q')])
        self.create_action('about', self.on_about_action)
        self.create_action('shortcuts', self.on_shortcuts_action, [primary_accel('question')])
        self.create_action('preferences', self.on_preferences_action, [primary_accel('comma')])

        scheme_action = Gio.SimpleAction.new_stateful(
            'color-scheme',
            GLib.VariantType.new('s'),
            GLib.Variant.new_string(self._prefs['color_scheme']),
        )
        scheme_action.connect('activate', self.on_color_scheme_action)
        self.add_action(scheme_action)
        self._apply_color_scheme(self._prefs['color_scheme'])

    def do_startup(self):
        Adw.Application.do_startup(self)
        display = Gdk.Display.get_default()
        if display is not None:
            if self._pkgdatadir:
                icons_dir = os.path.join(os.path.dirname(self._pkgdatadir), 'icons')
                if os.path.isdir(icons_dir):
                    icon_theme = Gtk.IconTheme.get_for_display(display)
                    icon_theme.add_search_path(icons_dir)
            css = Gtk.CssProvider()
            css_text = """
                .chalkboard-dock {
                    background-color: color-mix(in srgb, var(--card-bg-color) 92%, transparent);
                    color: var(--card-fg-color);
                    border: 1px solid color-mix(in srgb, var(--window-fg-color) 11%, transparent);
                    border-radius: 14px;
                    padding: 4px;
                    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.20), 0 1px 3px rgba(0, 0, 0, 0.12);
                }
                .chalkboard-focus-exit {
                    border-radius: 999px;
                    min-width: 32px;
                    min-height: 32px;
                    padding: 0;
                    opacity: 0.72;
                    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.18), 0 1px 2px rgba(0, 0, 0, 0.10);
                    transition: opacity 150ms ease, background-color 150ms ease;
                }
                .chalkboard-focus-exit:hover {
                    opacity: 1.0;
                }
                toastoverlay.chalkboard-toolbar-visible toast {
                    margin-bottom: 66px;
                }
                .chalkboard-toolbar-scroll {
                    background: transparent;
                    border: none;
                }
                .chalkboard-toolbar-scroll > scrollbar {
                    opacity: 0;
                }
                .chalkboard-dock-sep {
                    min-width: 1px;
                    min-height: 20px;
                    margin: 8px 4px;
                    background-color: color-mix(in srgb, var(--window-fg-color) 12%, transparent);
                }
                .chalkboard-tool-btn,
                .chalkboard-dock-btn {
                    background: transparent;
                    border: none;
                    box-shadow: none;
                    border-radius: 10px;
                    transition: background-color 140ms ease, color 140ms ease;
                }
                .chalkboard-tool-btn {
                    min-width: 38px;
                    min-height: 38px;
                    padding: 0;
                }
                .chalkboard-dock-btn {
                    min-height: 38px;
                    min-width: 34px;
                    padding: 0 6px;
                }
                .chalkboard-zoom-btn > button {
                    background: transparent;
                    border: none;
                    box-shadow: none;
                    border-radius: 10px;
                    min-height: 38px;
                    padding: 0 10px;
                    font-weight: 600;
                }
                .chalkboard-tool-btn:hover,
                .chalkboard-dock-btn:hover,
                .chalkboard-zoom-btn > button:hover {
                    background-color: color-mix(in srgb, var(--window-fg-color) 9%, transparent);
                }
                .chalkboard-tool-btn:checked {
                    background-color: var(--accent-bg-color);
                    color: var(--accent-fg-color);
                }
                .chalkboard-tool-btn:checked:hover {
                    background-color: color-mix(in srgb, var(--accent-bg-color) 88%, white);
                }
                .chalkboard-key-badge {
                    font-size: 8.5px;
                    font-weight: 700;
                    line-height: 1;
                    opacity: 0.52;
                    margin-right: 3px;
                    margin-bottom: 2px;
                }
                .chalkboard-tool-btn:checked .chalkboard-key-badge {
                    opacity: 0.88;
                }
                .chalkboard-zoom-btn {
                    padding: 0;
                }
                .chalkboard-pop-item {
                    padding: 6px 10px;
                    border-radius: 8px;
                }
                .chalkboard-status-pill {
                    min-height: 46px;
                    padding: 0 14px;
                    font-size: 12px;
                    font-weight: 600;
                    color: color-mix(in srgb, var(--card-fg-color) 72%, transparent);
                }
                .chalkboard-status-pill:hover:not(:disabled) {
                    color: var(--card-fg-color);
                    border-color: color-mix(in srgb, var(--window-fg-color) 20%, transparent);
                }
                .chalkboard-status-pill:disabled {
                    opacity: 0.55;
                }
                .chalkboard-status-pill.is-selection {
                    color: var(--accent-color);
                    border-color: color-mix(in srgb, var(--accent-bg-color) 45%, transparent);
                }
                .chalkboard-inspector {
                    padding: 0;
                    border-radius: 14px;
                }
                .chalkboard-inspector-header {
                    padding: 5px 8px 5px 12px;
                    min-height: 34px;
                }
                .chalkboard-inspector-title {
                    font-size: 11.5px;
                    font-weight: 700;
                    letter-spacing: 0.03em;
                    color: color-mix(in srgb, var(--card-fg-color) 88%, transparent);
                }
                .chalkboard-inspector-toggle {
                    min-width: 24px;
                    min-height: 24px;
                    padding: 0;
                    border-radius: 7px;
                }
                .chalkboard-inspector-toggle:hover {
                    background-color: color-mix(in srgb, var(--window-fg-color) 10%, transparent);
                }
                .chalkboard-inspector-sep {
                    background-color: color-mix(in srgb, var(--window-fg-color) 9%, transparent);
                    min-height: 1px;
                }
                .chalkboard-inspector-label {
                    font-size: 10.5px;
                    font-weight: 600;
                    letter-spacing: 0.04em;
                    text-transform: uppercase;
                    color: color-mix(in srgb, var(--card-fg-color) 56%, transparent);
                }
                .chalkboard-inspector-value {
                    font-size: 11px;
                    font-weight: 600;
                    font-variant-numeric: tabular-nums;
                    color: color-mix(in srgb, var(--card-fg-color) 72%, transparent);
                }
                .chalkboard-inspector-swatch {
                    min-width: 28px;
                    min-height: 28px;
                    padding: 0;
                    border: none;
                    box-shadow: none;
                    background: transparent;
                    border-radius: 999px;
                }
                .chalkboard-inspector-swatch:hover {
                    background-color: color-mix(in srgb, var(--window-fg-color) 8%, transparent);
                }
                .chalkboard-seg {
                    background-color: color-mix(in srgb, var(--window-fg-color) 6%, transparent);
                    border-radius: 9px;
                    padding: 2px;
                }
                .chalkboard-seg button {
                    background: transparent;
                    border: none;
                    box-shadow: none;
                    border-radius: 7px;
                    min-height: 26px;
                    min-width: 0;
                    padding: 0 6px;
                    font-size: 11.5px;
                    font-weight: 500;
                    color: color-mix(in srgb, var(--card-fg-color) 72%, transparent);
                }
                .chalkboard-seg button:hover {
                    color: var(--card-fg-color);
                    background-color: color-mix(in srgb, var(--window-fg-color) 7%, transparent);
                }
                .chalkboard-seg button:checked {
                    background-color: color-mix(in srgb, var(--window-fg-color) 14%, var(--card-bg-color));
                    color: var(--card-fg-color);
                    font-weight: 600;
                    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.20),
                                inset 0 0 0 1px color-mix(in srgb, var(--accent-bg-color) 42%, transparent);
                }
                .chalkboard-inspector scale {
                    padding-top: 2px;
                    padding-bottom: 2px;
                }
                .chalkboard-inspector scale trough {
                    min-height: 4px;
                    border-radius: 999px;
                }
                .chalkboard-inspector scale slider {
                    min-width: 14px;
                    min-height: 14px;
                    margin: -5px;
                }
                .chalkboard-table-row {
                    background-color: color-mix(in srgb, var(--window-fg-color) 4.5%, transparent);
                    border: 1px solid color-mix(in srgb, var(--window-fg-color) 8%, transparent);
                    border-radius: 8px;
                    padding: 5px;
                }
                .chalkboard-table-row entry {
                    min-height: 26px;
                    font-size: 11.5px;
                    padding-left: 6px;
                    padding-right: 6px;
                }
                .chalkboard-table-row dropdown > button {
                    min-height: 26px;
                    padding: 0 6px;
                    font-size: 11px;
                }
                .chalkboard-schema-panel {
                    padding: 0;
                    border-radius: 14px;
                }
                .chalkboard-schema-count {
                    font-size: 10.5px;
                    font-weight: 600;
                    padding: 2px 7px;
                    border-radius: 999px;
                    background-color: color-mix(in srgb, var(--window-fg-color) 7%, transparent);
                    color: color-mix(in srgb, var(--card-fg-color) 65%, transparent);
                }
                .chalkboard-schema-card {
                    padding: 6px;
                    border-radius: 9px;
                    border: 1px solid color-mix(in srgb, var(--window-fg-color) 8%, transparent);
                }
                .chalkboard-schema-card.is-active {
                    background-color: color-mix(in srgb, var(--accent-bg-color) 8%, transparent);
                    border-color: color-mix(in srgb, var(--accent-bg-color) 55%, transparent);
                    box-shadow: inset 3px 0 0 var(--accent-bg-color);
                }
                .chalkboard-schema-card entry {
                    min-height: 27px;
                    font-size: 11.5px;
                    padding-left: 7px;
                    padding-right: 7px;
                }
                .chalkboard-schema-type-entry {
                    font-family: monospace;
                }
                .chalkboard-schema-key > button {
                    min-height: 27px;
                    min-width: 52px;
                    padding: 0 6px;
                    font-size: 10.5px;
                    font-weight: 700;
                    border-radius: 7px;
                }
                .chalkboard-schema-key.is-pk > button {
                    background-color: rgba(229, 165, 10, 0.18);
                    color: rgb(229, 165, 10);
                    border: 1px solid rgba(229, 165, 10, 0.55);
                }
                .chalkboard-schema-key.is-fk > button {
                    background-color: rgba(53, 132, 228, 0.18);
                    color: rgb(53, 132, 228);
                    border: 1px solid rgba(53, 132, 228, 0.55);
                }
                .chalkboard-schema-key.is-uq > button {
                    background-color: rgba(46, 194, 126, 0.18);
                    color: rgb(46, 194, 126);
                    border: 1px solid rgba(46, 194, 126, 0.55);
                }
                .chalkboard-schema-footer {
                    padding: 9px 10px;
                }
                .chalkboard-table-icon-btn {
                    min-width: 24px;
                    min-height: 24px;
                    padding: 0;
                    border-radius: 6px;
                }
                .chalkboard-type-picker-btn > button {
                    min-width: 24px;
                    min-height: 27px;
                    padding: 0;
                    border-radius: 7px;
                }
                .chalkboard-type-menu-item {
                    font-family: monospace;
                    font-size: 11px;
                    font-weight: 600;
                    padding: 4px 10px;
                    border-radius: 6px;
                }
                .chalkboard-table-add-btn {
                    min-height: 32px;
                    padding: 0 12px;
                    font-size: 12px;
                    font-weight: 600;
                    border-radius: 9px;
                    background-color: var(--accent-bg-color);
                    color: var(--accent-fg-color);
                    border: none;
                    box-shadow: none;
                }
                .chalkboard-table-add-btn:hover {
                    background-color: color-mix(in srgb, var(--accent-bg-color) 88%, white);
                }
                .chalkboard-inspector button:disabled {
                    opacity: 0.4;
                }
                """
            if hasattr(css, 'load_from_string'):
                css.load_from_string(css_text)
            else:
                css.load_from_data(css_text.encode('utf-8'))
            Gtk.StyleContext.add_provider_for_display(
                display,
                css,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

    def do_activate(self):
        """Raise the main window, creating it if necessary."""
        win = self.props.active_window
        if not win:
            win = ChalkboardWindow(application=self)
            self._apply_prefs_to_window(win)
        win.present()

    def do_open(self, files, n_files, _hint):
        """Open a board file passed from Files or the command line."""
        self.do_activate()
        win = self.props.active_window
        if win is not None and n_files > 0:
            path = files[0].get_path()
            if path:
                win.request_open_path(path)

    def on_quit_action(self, *_args):
        """Close open windows via close-request so unsaved changes prompt first."""
        windows = list(self.get_windows())
        if not windows:
            self.quit()
            return
        for win in windows:
            win.close()

    def on_about_action(self, *args):
        """Callback for the app.about action."""
        about = Adw.AboutDialog(
            application_name=APP_NAME,
            application_icon=APP_ID,
            developer_name='Yash Gaurkar',
            version=self._version,
            release_notes_version='2.6.6',
            release_notes=(
                '<p>Adds a native Database Table shape with a dedicated Table Schema panel, redesigns the sticky Style inspector, and fixes inline text editing.</p>'
                '<ul>'
                '<li>Added native Database Table shape (<code>G</code>) with crisp vector rendering, PK/FK/UQ badges, row-level arrow binding, and on-canvas <code>+ Add field</code> pill.</li>'
                '<li>Added dedicated right-side Table Schema panel with pinned table name, SQL type picker, constraint badges, reorder controls, and sticky Add field footer.</li>'
                '<li>Redesigned Style inspector as a compact sticky panel with circular swatches, segmented pills, and inline value readouts.</li>'
                '<li>Fixed sticky note white-on-yellow editing, upward text shift on edit, multi-line clipping, and table font serialization.</li>'
                '<li>Made standalone text auto-expand while typing and added <code>Ctrl+Enter</code> (<code>Cmd+Enter</code> on macOS) to finish editing.</li>'
                '</ul>'
            ),
            translator_credits=_('translator-credits'),
            developers=['Yash Gaurkar'],
            copyright='© 2026 Yash Gaurkar',
            website='https://chalkboard.yashgaurkar.me/',
            issue_url='https://github.com/yashG0/chalkboard/issues',
            license_type=Gtk.License.GPL_3_0,
        )
        about.add_link(_('GitHub Repository'), 'https://github.com/yashG0/chalkboard')
        about.present(self.props.active_window)

    def on_shortcuts_action(self, *args):
        """Show the keyboard shortcuts dialog."""
        builder = Gtk.Builder.new_from_resource(f'{RESOURCE_BASE_PATH}/shortcuts-dialog.ui')
        dialog = builder.get_object('shortcuts_dialog')
        if dialog is not None:
            dialog.present(self.props.active_window)

    def _apply_color_scheme(self, value: str) -> None:
        manager = Adw.StyleManager.get_default()
        if value == 'light':
            manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        elif value == 'dark':
            manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        else:
            manager.set_color_scheme(Adw.ColorScheme.DEFAULT)

    def _apply_prefs_to_window(self, win: ChalkboardWindow) -> None:
        win.canvas.background_style = self._prefs['background_style']
        win.canvas.show_origin_axes = self._prefs['show_origin_axes']
        win.canvas.corner_radius = self._prefs['corner_radius']
        win.canvas.page_mode = self._prefs['page_mode']
        win.canvas.page_preset = self._prefs['page_preset']
        win.canvas.clear_render_cache()
        win.canvas.queue_draw()

    def _update_preferences(
        self,
        *,
        color_scheme: str,
        background_style: str,
        show_origin_axes: bool,
        corner_radius: int,
        page_mode: bool,
        page_preset: str,
    ) -> None:
        self._prefs = {
            'color_scheme': color_scheme,
            'background_style': background_style,
            'show_origin_axes': show_origin_axes,
            'corner_radius': corner_radius,
            'page_mode': page_mode,
            'page_preset': page_preset,
        }
        action = self.lookup_action('color-scheme')
        if action is not None:
            action.set_state(GLib.Variant.new_string(color_scheme))
        self._apply_color_scheme(color_scheme)
        for win in self.get_windows():
            if hasattr(win, 'canvas'):
                self._apply_prefs_to_window(win)
        try:
            save_preferences(self._prefs)
        except OSError as exc:
            _log.warning('Could not save preferences: %s', exc)

    def on_color_scheme_action(self, action, parameter):
        value = parameter.get_string()
        action.set_state(parameter)
        self._prefs['color_scheme'] = value
        self._apply_color_scheme(value)
        try:
            save_preferences(self._prefs)
        except OSError as exc:
            _log.warning('Could not save preferences: %s', exc)

    def on_preferences_action(self, widget, _param):
        """Open the Chalkboard Preferences dialog."""
        win = self.props.active_window
        if win is None:
            return
        show_preferences_dialog(
            win,
            color_scheme=self._prefs['color_scheme'],
            background_style=self._prefs['background_style'],
            show_origin_axes=self._prefs['show_origin_axes'],
            corner_radius=self._prefs['corner_radius'],
            page_mode=self._prefs['page_mode'],
            page_preset=self._prefs['page_preset'],
            on_change=self._update_preferences,
        )

    def create_action(self, name, callback, shortcuts=None):
        """Add an application action with optional accelerators."""
        action = Gio.SimpleAction.new(name, None)
        action.connect('activate', callback)
        self.add_action(action)
        if shortcuts:
            self.set_accels_for_action(f'app.{name}', shortcuts)
