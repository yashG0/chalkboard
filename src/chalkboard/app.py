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
from .config import APP_ID, APP_NAME, APP_VERSION, RESOURCE_BASE_PATH
from .hud.preferences_dialog import show_preferences_dialog
from .io.json import load_preferences, save_preferences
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
        self._prefs = load_preferences()
        self.create_action('quit', lambda *_: self.quit(), ['<control>q'])
        self.create_action('about', self.on_about_action)
        self.create_action('shortcuts', self.on_shortcuts_action, ['<control>question'])
        self.create_action('preferences', self.on_preferences_action, ['<control>comma'])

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
            css.load_from_data(
                b"""
                .chalkboard-toolbar button {
                    padding-left: 10px;
                    padding-right: 10px;
                }
                .chalkboard-toolbar button:checked {
                    background-color: var(--accent-bg-color);
                    color: var(--accent-fg-color);
                }
                .chalkboard-toolbar button:checked:hover {
                    background-color: color-mix(in srgb, var(--accent-bg-color) 88%, white);
                }
                .chalkboard-inspector .linked button:checked {
                    background-color: color-mix(in srgb, var(--accent-bg-color) 24%, transparent);
                    color: var(--accent-color);
                    box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--accent-bg-color) 55%, transparent);
                }
                """
            )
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

    def on_about_action(self, *args):
        """Callback for the app.about action."""
        about = Adw.AboutDialog(
            application_name=APP_NAME,
            application_icon=APP_ID,
            developer_name='Yash Gaurkar',
            version=self._version,
            translator_credits=_('translator-credits'),
            developers=['Yash Gaurkar'],
            copyright='© 2026 Yash Gaurkar',
            website='https://chalkboard.yashgaurkar.me/',
            issue_url='https://github.com/yashG0/chalkboard/issues',
            license_type=Gtk.License.GPL_3_0,
        )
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
        win.canvas.queue_draw()

    def _update_preferences(
        self,
        *,
        color_scheme: str,
        background_style: str,
        show_origin_axes: bool,
    ) -> None:
        self._prefs = {
            'color_scheme': color_scheme,
            'background_style': background_style,
            'show_origin_axes': show_origin_axes,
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
            on_change=self._update_preferences,
        )

    def create_action(self, name, callback, shortcuts=None):
        """Add an application action with optional accelerators."""
        action = Gio.SimpleAction.new(name, None)
        action.connect('activate', callback)
        self.add_action(action)
        if shortcuts:
            self.set_accels_for_action(f'app.{name}', shortcuts)
