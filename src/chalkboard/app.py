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

from gi.repository import Adw, Gdk, Gio, Gtk
from .config import APP_ID, APP_NAME, APP_VERSION, RESOURCE_BASE_PATH
from .window import ChalkboardWindow


class ChalkboardApplication(Adw.Application):
    """The main application singleton class."""

    def __init__(self, version: str = APP_VERSION, pkgdatadir: str | None = None):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
            resource_base_path=RESOURCE_BASE_PATH,
        )
        self._version = version
        self._pkgdatadir = pkgdatadir
        self.create_action('quit', lambda *_: self.quit(), ['<control>q'])
        self.create_action('about', self.on_about_action)
        self.create_action('preferences', self.on_preferences_action)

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
        )
        about.present(self.props.active_window)

    def on_preferences_action(self, widget, _param):
        """Callback for the app.preferences action."""
        print('app.preferences action activated')

    def create_action(self, name, callback, shortcuts=None):
        """Add an application action with optional accelerators."""
        action = Gio.SimpleAction.new(name, None)
        action.connect('activate', callback)
        self.add_action(action)
        if shortcuts:
            self.set_accels_for_action(f'app.{name}', shortcuts)
