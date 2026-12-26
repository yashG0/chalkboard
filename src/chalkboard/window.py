# window.py
#
# Copyright 2026 Yash Gaurkar
#
# SPDX-License-Identifier: GPL-3.0-or-later

from gi.repository import Adw, Gtk

from .canvas.text_overlay import TextEditorOverlay
from .canvas.tools import Tool
from .canvas.widget import ChalkboardCanvas


@Gtk.Template(resource_path='/me/yashgaurkar/Chalkboard/window.ui')
class ChalkboardWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'ChalkboardWindow'

    canvas_overlay = Gtk.Template.Child()
    zoom_button = Gtk.Template.Child()
    undo_button = Gtk.Template.Child()
    redo_button = Gtk.Template.Child()
    tool_select = Gtk.Template.Child()
    tool_rect = Gtk.Template.Child()
    tool_ellipse = Gtk.Template.Child()
    tool_diamond = Gtk.Template.Child()
    tool_line = Gtk.Template.Child()
    tool_arrow = Gtk.Template.Child()
    tool_freehand = Gtk.Template.Child()
    tool_text = Gtk.Template.Child()
    tool_eraser = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.canvas = ChalkboardCanvas()
        self.canvas_overlay.set_child(self.canvas)
        self._text_editor = TextEditorOverlay(self.canvas_overlay)

        self._tool_buttons = {
            Tool.SELECT: self.tool_select,
            Tool.RECTANGLE: self.tool_rect,
            Tool.ELLIPSE: self.tool_ellipse,
            Tool.DIAMOND: self.tool_diamond,
            Tool.LINE: self.tool_line,
            Tool.ARROW: self.tool_arrow,
            Tool.FREEHAND: self.tool_freehand,
            Tool.TEXT: self.tool_text,
            Tool.ERASER: self.tool_eraser,
        }
        for tool, button in self._tool_buttons.items():
            button.connect('toggled', self._on_tool_toggled, tool)

        self.canvas.connect('camera-changed', self._on_camera_changed)
        self.canvas.connect('tool-changed', self._on_canvas_tool_changed)
        self.canvas.connect('history-changed', self._on_history_changed)
        self.canvas.connect('text-edit-requested', self._on_text_edit_requested)
        self.undo_button.connect('clicked', lambda *_: self.canvas.undo())
        self.redo_button.connect('clicked', lambda *_: self.canvas.redo())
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

    def _on_tool_toggled(self, button: Gtk.ToggleButton, tool: Tool) -> None:
        if button.get_active():
            self.canvas.set_tool(tool)

    def _on_canvas_tool_changed(self, _canvas, tool_name: str) -> None:
        tool = Tool(tool_name)
        button = self._tool_buttons.get(tool)
        if button is not None and not button.get_active():
            button.set_active(True)

    def _on_history_changed(self, _canvas) -> None:
        self.undo_button.set_sensitive(self.canvas.history.can_undo)
        self.redo_button.set_sensitive(self.canvas.history.can_redo)

    def _on_text_edit_requested(self, _canvas, shape_id: str, wx: float, wy: float) -> None:
        sx, sy = self.canvas.camera.world_to_screen(wx, wy)
        initial = ''
        if shape_id:
            shape = self.canvas.document.get_shape(shape_id)
            if shape is not None:
                initial = shape.text

        def _commit(text: str) -> None:
            self.canvas.commit_text(shape_id, wx, wy, text)
            self.canvas.grab_focus()

        self._text_editor.open(sx, sy, initial, _commit)
