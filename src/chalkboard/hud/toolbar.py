# SPDX-License-Identifier: GPL-3.0-or-later
"""Floating bottom-center icon dock tool palette with grouped tools and key badges."""

import math

import cairo
from gi.repository import Gtk

from ..canvas.tools import Tool

# (Tool, short label, tooltip, shortcut badge)
TOOL_ITEMS: tuple[tuple[Tool, str, str, str], ...] = (
    (Tool.SELECT, 'Select', 'Select', 'V'),
    (Tool.RECTANGLE, 'Rect', 'Rectangle', 'R'),
    (Tool.ELLIPSE, 'Ellipse', 'Ellipse', 'O'),
    (Tool.DIAMOND, 'Diamond', 'Diamond', 'D'),
    (Tool.CYLINDER, 'Database', 'Database (Cylinder)', 'B'),
    (Tool.TABLE, 'Table', 'Database Table', 'G'),
    (Tool.LINE, 'Line', 'Line', 'L'),
    (Tool.ARROW, 'Arrow', 'Arrow', 'A'),
    (Tool.FREEHAND, 'Pen', 'Freehand Pen', 'P'),
    (Tool.HIGHLIGHTER, 'Highlight', 'Highlighter', 'H'),
    (Tool.ERASER, 'Eraser', 'Eraser', 'X'),
    (Tool.TEXT, 'Text', 'Text', 'T'),
    (Tool.NOTE, 'Note', 'Sticky Note', 'N'),
    (Tool.FRAME, 'Frame', 'Frame', 'F'),
)

TOOL_GROUPS: tuple[tuple[Tool, ...], ...] = (
    (Tool.SELECT,),
    (Tool.RECTANGLE, Tool.ELLIPSE, Tool.DIAMOND, Tool.CYLINDER, Tool.TABLE, Tool.LINE, Tool.ARROW),
    (Tool.FREEHAND, Tool.HIGHLIGHTER, Tool.ERASER),
    (Tool.TEXT, Tool.NOTE, Tool.FRAME),
)

_TOOL_META: dict[Tool, tuple[str, str, str]] = {
    tool: (label, tooltip, key) for tool, label, tooltip, key in TOOL_ITEMS
}


def _make_tool_icon_draw_func(tool: Tool):
    """Return a Cairo draw callback rendering a crisp 18×18 symbolic icon for ``tool``."""

    def _draw(area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int) -> None:
        color = area.get_color()
        cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        cr.set_line_width(1.6)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)

        # Normalize drawing to an 18×18 logical canvas centered in the widget
        scale = min(width, height) / 18.0
        ox = (width - 18.0 * scale) / 2.0
        oy = (height - 18.0 * scale) / 2.0
        cr.save()
        cr.translate(ox, oy)
        cr.scale(scale, scale)

        if tool == Tool.SELECT:
            cr.move_to(4.2, 2.5)
            cr.line_to(4.2, 14.5)
            cr.line_to(7.5, 11.4)
            cr.line_to(9.8, 15.6)
            cr.line_to(11.6, 14.7)
            cr.line_to(9.3, 10.6)
            cr.line_to(13.8, 10.4)
            cr.close_path()
            cr.stroke()

        elif tool == Tool.RECTANGLE:
            r = 2.0
            x, y, w, h = 2.6, 4.0, 12.8, 10.0
            cr.new_sub_path()
            cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
            cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
            cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
            cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
            cr.close_path()
            cr.stroke()

        elif tool == Tool.ELLIPSE:
            cr.arc(9.0, 9.0, 6.2, 0, 2 * math.pi)
            cr.stroke()

        elif tool == Tool.DIAMOND:
            cr.move_to(9.0, 2.2)
            cr.line_to(15.8, 9.0)
            cr.line_to(9.0, 15.8)
            cr.line_to(2.2, 9.0)
            cr.close_path()
            cr.stroke()

        elif tool == Tool.CYLINDER:
            # Database cylinder icon
            cr.save()
            cr.translate(9.0, 5.0)
            cr.scale(5.8, 2.3)
            cr.arc(0.0, 0.0, 1.0, 0.0, 2.0 * math.pi)
            cr.restore()
            cr.stroke()
            cr.move_to(3.2, 5.0)
            cr.line_to(3.2, 13.0)
            cr.move_to(14.8, 5.0)
            cr.line_to(14.8, 13.0)
            cr.stroke()
            cr.save()
            cr.translate(9.0, 13.0)
            cr.scale(5.8, 2.3)
            cr.arc(0.0, 0.0, 1.0, 0.0, math.pi)
            cr.restore()
            cr.stroke()

        elif tool == Tool.TABLE:
            # Database table icon with header band and row dividers
            r = 1.6
            x, y, w, h = 2.6, 3.0, 12.8, 12.0
            cr.new_sub_path()
            cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
            cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
            cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
            cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
            cr.close_path()
            cr.stroke()
            cr.move_to(x, y + 4.0)
            cr.line_to(x + w, y + 4.0)
            cr.move_to(x, y + 8.0)
            cr.line_to(x + w, y + 8.0)
            cr.move_to(x, y + 11.5)
            cr.line_to(x + w, y + 11.5)
            cr.move_to(x + 6.2, y + 4.0)
            cr.line_to(x + 6.2, y + h)
            cr.stroke()

        elif tool == Tool.LINE:
            cr.move_to(3.2, 14.6)
            cr.line_to(14.8, 3.4)
            cr.stroke()

        elif tool == Tool.ARROW:
            cr.move_to(3.2, 14.6)
            cr.line_to(14.5, 3.5)
            cr.stroke()
            cr.move_to(9.0, 3.5)
            cr.line_to(14.6, 3.4)
            cr.line_to(14.5, 9.0)
            cr.stroke()

        elif tool == Tool.FREEHAND:
            cr.move_to(12.8, 2.6)
            cr.line_to(15.4, 5.2)
            cr.line_to(6.6, 14.0)
            cr.line_to(3.0, 15.0)
            cr.line_to(4.0, 11.4)
            cr.close_path()
            cr.stroke()
            cr.move_to(10.8, 4.6)
            cr.line_to(13.4, 7.2)
            cr.stroke()

        elif tool == Tool.HIGHLIGHTER:
            # Soft highlight stroke underneath marker body
            cr.save()
            cr.set_source_rgba(color.red, color.green, color.blue, color.alpha * 0.28)
            cr.set_line_width(3.4)
            cr.move_to(3.2, 14.8)
            cr.line_to(9.6, 14.8)
            cr.stroke()
            cr.restore()
            cr.move_to(11.6, 2.6)
            cr.line_to(15.4, 6.4)
            cr.line_to(8.8, 13.0)
            cr.line_to(5.0, 13.4)
            cr.line_to(5.2, 9.6)
            cr.close_path()
            cr.stroke()
            cr.move_to(5.2, 9.6)
            cr.line_to(8.8, 13.0)
            cr.stroke()

        elif tool == Tool.ERASER:
            cr.move_to(4.4, 14.6)
            cr.line_to(14.8, 14.6)
            cr.stroke()
            cr.move_to(3.0, 10.2)
            cr.line_to(9.6, 3.6)
            cr.line_to(14.6, 8.6)
            cr.line_to(8.6, 14.6)
            cr.line_to(6.4, 14.6)
            cr.close_path()
            cr.stroke()
            cr.move_to(6.3, 7.0)
            cr.line_to(11.2, 11.9)
            cr.stroke()

        elif tool == Tool.TEXT:
            cr.move_to(4.0, 5.2)
            cr.line_to(4.0, 3.5)
            cr.line_to(14.0, 3.5)
            cr.line_to(14.0, 5.2)
            cr.stroke()
            cr.move_to(9.0, 3.5)
            cr.line_to(9.0, 14.6)
            cr.stroke()
            cr.move_to(6.5, 14.6)
            cr.line_to(11.5, 14.6)
            cr.stroke()

        elif tool == Tool.NOTE:
            cr.move_to(3.2, 3.2)
            cr.line_to(14.8, 3.2)
            cr.line_to(14.8, 10.8)
            cr.line_to(10.8, 14.8)
            cr.line_to(3.2, 14.8)
            cr.close_path()
            cr.stroke()
            cr.move_to(10.8, 14.8)
            cr.line_to(10.8, 10.8)
            cr.line_to(14.8, 10.8)
            cr.stroke()

        elif tool == Tool.FRAME:
            # Architectural # frame symbol
            cr.move_to(6.2, 2.8)
            cr.line_to(6.2, 15.2)
            cr.move_to(11.8, 2.8)
            cr.line_to(11.8, 15.2)
            cr.move_to(2.8, 6.2)
            cr.line_to(15.2, 6.2)
            cr.move_to(2.8, 11.8)
            cr.line_to(15.2, 11.8)
            cr.stroke()

        cr.restore()

    return _draw


class FloatingToolbar(Gtk.ScrolledWindow):
    """Compact floating icon dock anchored at the bottom center of the canvas."""

    def __init__(self, canvas, **kwargs):
        super().__init__(**kwargs)
        self._canvas = canvas
        self._buttons: dict[Tool, Gtk.ToggleButton] = {}
        self._icon_areas: dict[Tool, Gtk.DrawingArea] = {}

        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.set_propagate_natural_width(True)
        self.set_propagate_natural_height(True)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.END)
        self.set_margin_start(14)
        self.set_margin_end(14)
        self.set_margin_bottom(14)
        self.add_css_class('chalkboard-toolbar-scroll')

        dock = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        dock.add_css_class('chalkboard-dock')
        dock.add_css_class('chalkboard-toolbar')
        self.set_child(dock)

        first = None
        for group_idx, group in enumerate(TOOL_GROUPS):
            if group_idx > 0:
                sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
                sep.add_css_class('chalkboard-dock-sep')
                dock.append(sep)
            for tool in group:
                _label, title, key = _TOOL_META[tool]
                tooltip = f'{title} ({key})'

                btn = Gtk.ToggleButton()
                btn.add_css_class('chalkboard-tool-btn')
                btn.set_tooltip_text(tooltip)
                btn.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
                btn.set_focus_on_click(False)

                overlay = Gtk.Overlay()
                overlay.set_halign(Gtk.Align.FILL)
                overlay.set_valign(Gtk.Align.FILL)

                icon = Gtk.DrawingArea()
                icon.set_content_width(18)
                icon.set_content_height(18)
                icon.set_halign(Gtk.Align.CENTER)
                icon.set_valign(Gtk.Align.CENTER)
                icon.set_draw_func(_make_tool_icon_draw_func(tool))
                overlay.set_child(icon)

                badge = Gtk.Label(label=key)
                badge.add_css_class('chalkboard-key-badge')
                badge.set_halign(Gtk.Align.END)
                badge.set_valign(Gtk.Align.END)
                overlay.add_overlay(badge)

                btn.set_child(overlay)

                if first is None:
                    first = btn
                    btn.set_active(True)
                else:
                    btn.set_group(first)
                btn.connect('toggled', self._on_toggled, tool)
                self._buttons[tool] = btn
                self._icon_areas[tool] = icon
                dock.append(btn)

        self._canvas.connect('tool-changed', self._on_canvas_tool_changed)

    def _on_toggled(self, button: Gtk.ToggleButton, tool: Tool) -> None:
        area = self._icon_areas.get(tool)
        if area is not None:
            area.queue_draw()
        if button.get_active():
            self._canvas.set_tool(tool)

    def _on_canvas_tool_changed(self, _canvas, tool_name: str) -> None:
        tool = Tool(tool_name)
        btn = self._buttons.get(tool)
        if btn is not None and not btn.get_active():
            btn.set_active(True)
        for area in self._icon_areas.values():
            area.queue_draw()
