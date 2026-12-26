# app.py
#
# Copyright 2026 Yash Gaurkar
#
# SPDX-License-Identifier: GPL-3.0-or-later

from gettext import gettext as _
import os

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, Gdk, Gio, GLib, Gtk
from .config import APP_ID, APP_NAME, APP_VERSION, RESOURCE_BASE_PATH
from .window import ChalkboardWindow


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
        self.create_action('quit', lambda *_: self.quit(), ['<control>q'])
        self.create_action('about', self.on_about_action)
        self.create_action('shortcuts', self.on_shortcuts_action, ['<control>question'])
        self.create_action('preferences', self.on_preferences_action)

        scheme_action = Gio.SimpleAction.new_stateful(
            'color-scheme',
            GLib.VariantType.new('s'),
            GLib.Variant.new_string('default'),
        )
        scheme_action.connect('activate', self.on_color_scheme_action)
        self.add_action(scheme_action)

    def do_startup(self):
        Adw.Application.do_startup(self)
        if self._pkgdatadir:
            icons_dir = os.path.join(os.path.dirname(self._pkgdatadir), 'icons')
            display = Gdk.Display.get_default()
            if display is not None and os.path.isdir(icons_dir):
                icon_theme = Gtk.IconTheme.get_for_display(display)
                icon_theme.add_search_path(icons_dir)

    def do_activate(self):
        """Raise the main window, creating it if necessary."""
        win = self.props.active_window
        if not win:
            win = ChalkboardWindow(application=self)
        win.present()

    def do_open(self, files, n_files, _hint):
        """Open a board file passed from Files or the command line."""
        self.do_activate()
        win = self.props.active_window
        if win is not None and n_files > 0:
            path = files[0].get_path()
            if path:
                win.open_path(path)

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
            website='https://github.com/yashG0/chalkboard',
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

    def on_color_scheme_action(self, action, parameter):
        value = parameter.get_string()
        action.set_state(parameter)
        manager = Adw.StyleManager.get_default()
        if value == 'light':
            manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        elif value == 'dark':
            manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        else:
            manager.set_color_scheme(Adw.ColorScheme.DEFAULT)

    def on_preferences_action(self, widget, _param):
        """Callback for the app.preferences action."""
        win = self.props.active_window
        if win is not None and hasattr(win, 'show_toast'):
            win.show_toast('Use the Style Inspector and Theme menu to customize Chalkboard')

    def create_action(self, name, callback, shortcuts=None):
        """Add an application action with optional accelerators."""
        action = Gio.SimpleAction.new(name, None)
        action.connect('activate', callback)
        self.add_action(action)
        if shortcuts:
            self.set_accels_for_action(f'app.{name}', shortcuts)
