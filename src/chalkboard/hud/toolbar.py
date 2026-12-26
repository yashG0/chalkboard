# SPDX-License-Identifier: GPL-3.0-or-later
"""Floating bottom-center tldraw-style tool palette."""

from gi.repository import Gtk

from ..canvas.tools import Tool

TOOL_ITEMS: tuple[tuple[Tool, str, str], ...] = (
    (Tool.SELECT, 'Select', 'Select (V)'),
    (Tool.RECTANGLE, 'Rect', 'Rectangle (R)'),
    (Tool.ELLIPSE, 'Ellipse', 'Ellipse (O)'),
    (Tool.DIAMOND, 'Diamond', 'Diamond (D)'),
    (Tool.LINE, 'Line', 'Line (L)'),
    (Tool.ARROW, 'Arrow', 'Arrow (A)'),
    (Tool.FREEHAND, 'Pen', 'Freehand Pen (P)'),
    (Tool.HIGHLIGHTER, 'Highlight', 'Highlighter (H)'),
    (Tool.TEXT, 'Text', 'Text (T)'),
    (Tool.FRAME, 'Frame', 'Frame (F)'),
    (Tool.NOTE, 'Note', 'Sticky Note (N)'),
    (Tool.ERASER, 'Eraser', 'Eraser (X)'),
)


class FloatingToolbar(Gtk.ScrolledWindow):
    """Compact floating pill toolbar anchored at the bottom center of the canvas."""

    def __init__(self, canvas, **kwargs):
        super().__init__(**kwargs)
        self._canvas = canvas
        self._buttons: dict[Tool, Gtk.ToggleButton] = {}

        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.set_propagate_natural_width(True)
        self.set_propagate_natural_height(True)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.END)
        self.set_margin_start(14)
        self.set_margin_end(14)
        self.set_margin_bottom(14)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        box.add_css_class('linked')
        box.add_css_class('card')
        box.add_css_class('chalkboard-toolbar')
        self.set_child(box)

        first = None
        for tool, label, tooltip in TOOL_ITEMS:
            btn = Gtk.ToggleButton.new_with_label(label)
            btn.set_tooltip_text(tooltip)
            btn.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
            if first is None:
                first = btn
                btn.set_active(True)
            else:
                btn.set_group(first)
            btn.connect('toggled', self._on_toggled, tool)
            self._buttons[tool] = btn
            box.append(btn)

        self._canvas.connect('tool-changed', self._on_canvas_tool_changed)

    def _on_toggled(self, button: Gtk.ToggleButton, tool: Tool) -> None:
        if button.get_active():
            self._canvas.set_tool(tool)

    def _on_canvas_tool_changed(self, _canvas, tool_name: str) -> None:
        tool = Tool(tool_name)
        btn = self._buttons.get(tool)
        if btn is not None and not btn.get_active():
            btn.set_active(True)
