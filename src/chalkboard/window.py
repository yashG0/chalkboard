# window.py
#
# Copyright 2026 Yash Gaurkar
#
# SPDX-License-Identifier: GPL-3.0-or-later

from gi.repository import Adw, Gtk

from .canvas.widget import ChalkboardCanvas


@Gtk.Template(resource_path='/me/yashgaurkar/Chalkboard/window.ui')
class ChalkboardWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'ChalkboardWindow'

    canvas_container = Gtk.Template.Child()
    zoom_button = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.canvas = ChalkboardCanvas()
        self.canvas_container.append(self.canvas)

        self.canvas.connect('camera-changed', self._on_camera_changed)
        self.zoom_button.connect('clicked', lambda *_: self.canvas.reset_view())
        self.connect('map', self._on_first_map)
        self._centered = False

    def _on_first_map(self, _widget) -> None:
        if not self._centered:
            self._centered = True
            width = self.canvas.get_width() or self.get_default_size()[0]
            height = self.canvas.get_height() or self.get_default_size()[1]
            self.canvas.camera.center_on(0.0, 0.0, width, height)
            self.canvas.queue_draw()

    def _on_camera_changed(self, _canvas) -> None:
        pct = round(self.canvas.camera.zoom * 100)
        self.zoom_button.set_label(f'{pct}%')
