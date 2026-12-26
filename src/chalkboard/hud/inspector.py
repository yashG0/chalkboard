# SPDX-License-Identifier: GPL-3.0-or-later
"""Floating properties inspector panel for styling and layer ordering."""

from gi.repository import Gtk

from ..core.history import ReorderShapesCommand, StyleChangeCommand
from ..core.style import FILL_PALETTE, STROKE_PALETTE, StrokeStyle

STROKE_PRESETS = STROKE_PALETTE
FILL_PRESETS = FILL_PALETTE


class PropertiesInspector(Gtk.Box):
    """Floating style and layer-order inspector bound to ``ChalkboardCanvas``."""

    def __init__(self, canvas, **kwargs):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, **kwargs)
        self._canvas = canvas
        self._syncing = False

        self.add_css_class('card')
        self.set_halign(Gtk.Align.START)
        self.set_valign(Gtk.Align.START)
        self.set_margin_start(14)
        self.set_margin_top(14)
        self.set_size_request(210, -1)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        inner.set_margin_start(12)
        inner.set_margin_end(12)
        inner.set_margin_top(12)
        inner.set_margin_bottom(12)
        self.append(inner)

        # Stroke color row
        inner.append(_section_label('Stroke'))
        stroke_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for color, name in STROKE_PRESETS:
            stroke_box.append(self._color_button(color, name, is_fill=False))
        inner.append(stroke_box)

        # Fill color row
        inner.append(_section_label('Fill'))
        fill_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for color, name in FILL_PRESETS:
            fill_box.append(self._color_button(color, name, is_fill=True))
        inner.append(fill_box)

        # Stroke width
        inner.append(_section_label('Stroke Width'))
        self._width_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1.0, 14.0, 0.5)
        self._width_scale.set_draw_value(True)
        self._width_scale.set_value_pos(Gtk.PositionType.RIGHT)
        self._width_scale.set_value(2.0)
        self._width_scale.connect('value-changed', self._on_width_changed)
        inner.append(self._width_scale)

        # Stroke style
        inner.append(_section_label('Stroke Style'))
        style_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        style_box.add_css_class('linked')
        self._style_buttons: dict[StrokeStyle, Gtk.ToggleButton] = {}
        first = None
        for st, label in (
            (StrokeStyle.SOLID, 'Solid'),
            (StrokeStyle.DASHED, 'Dash'),
            (StrokeStyle.DOTTED, 'Dot'),
        ):
            btn = Gtk.ToggleButton.new_with_label(label)
            btn.set_hexpand(True)
            if first is None:
                first = btn
                btn.set_active(True)
            else:
                btn.set_group(first)
            btn.connect('toggled', self._on_stroke_style_toggled, st)
            self._style_buttons[st] = btn
            style_box.append(btn)
        inner.append(style_box)

        # Rendering feel: Clean vs Hand-drawn
        inner.append(_section_label('Rendering'))
        rough_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        rough_box.add_css_class('linked')
        self._clean_btn = Gtk.ToggleButton.new_with_label('Clean')
        self._clean_btn.set_hexpand(True)
        self._clean_btn.set_active(True)
        self._sketch_btn = Gtk.ToggleButton.new_with_label('Sketchy')
        self._sketch_btn.set_hexpand(True)
        self._sketch_btn.set_group(self._clean_btn)
        self._clean_btn.connect('toggled', lambda b: self._apply_style_change(rough=False) if b.get_active() else None)
        self._sketch_btn.connect('toggled', lambda b: self._apply_style_change(rough=True) if b.get_active() else None)
        rough_box.append(self._clean_btn)
        rough_box.append(self._sketch_btn)
        inner.append(rough_box)

        # Opacity
        inner.append(_section_label('Opacity'))
        self._opacity_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.1, 1.0, 0.05)
        self._opacity_scale.set_draw_value(True)
        self._opacity_scale.set_value_pos(Gtk.PositionType.RIGHT)
        self._opacity_scale.set_value(1.0)
        self._opacity_scale.connect('value-changed', self._on_opacity_changed)
        inner.append(self._opacity_scale)

        # Layer ordering
        inner.append(_section_label('Layers'))
        layer_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        layer_box.add_css_class('linked')
        for icon, tip, mode in (
            ('go-bottom-symbolic', 'Send to Back (Ctrl+Shift+[)', 'back'),
            ('go-down-symbolic', 'Send Backward (Ctrl+[)', 'backward'),
            ('go-up-symbolic', 'Bring Forward (Ctrl+])', 'forward'),
            ('go-top-symbolic', 'Bring to Front (Ctrl+Shift+])', 'front'),
        ):
            btn = Gtk.Button.new_from_icon_name(icon)
            btn.set_tooltip_text(tip)
            btn.set_hexpand(True)
            btn.connect('clicked', self._on_reorder_clicked, mode)
            layer_box.append(btn)
        inner.append(layer_box)

        # Align & Distribute
        inner.append(_section_label('Align & Distribute'))
        align_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        align_box.add_css_class('linked')
        for label, tip, mode in (
            ('L', 'Align Left', 'left'),
            ('C', 'Align Center Horizontally', 'center_x'),
            ('R', 'Align Right', 'right'),
            ('T', 'Align Top', 'top'),
            ('M', 'Align Middle Vertically', 'center_y'),
            ('B', 'Align Bottom', 'bottom'),
        ):
            btn = Gtk.Button.new_with_label(label)
            btn.set_tooltip_text(tip)
            btn.set_hexpand(True)
            btn.connect('clicked', lambda _b, m=mode: self._canvas.align_selected(m))
            align_box.append(btn)
        inner.append(align_box)

        dist_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        dist_box.add_css_class('linked')
        for label, tip, axis in (
            ('Dist H', 'Distribute Horizontally', 'h'),
            ('Dist V', 'Distribute Vertically', 'v'),
        ):
            btn = Gtk.Button.new_with_label(label)
            btn.set_tooltip_text(tip)
            btn.set_hexpand(True)
            btn.connect('clicked', lambda _b, a=axis: self._canvas.distribute_selected(a))
            dist_box.append(btn)
        inner.append(dist_box)

        self._canvas.connect('selection-changed', lambda *_: self.sync_from_selection())
        self.sync_from_selection()

    def _color_button(self, color: str, name: str, *, is_fill: bool) -> Gtk.Button:
        btn = Gtk.Button()
        btn.set_tooltip_text(name)
        btn.set_size_request(26, 26)
        swatch = Gtk.DrawingArea()
        swatch.set_content_width(14)
        swatch.set_content_height(14)
        swatch.set_draw_func(_make_swatch_draw_func(color))
        btn.set_child(swatch)
        btn.connect('clicked', self._on_color_clicked, color, is_fill)
        return btn

    def _apply_style_change(self, *, coalesce_key: str | None = None, **changes) -> None:
        if self._syncing:
            return
        for key, value in changes.items():
            setattr(self._canvas.active_style, key, value)

        selected = [s for s in self._canvas.document.shapes if s.id in self._canvas.selected_ids]
        if not selected:
            return
        before = {s.id: s.style.copy() for s in selected}
        after = {}
        for s in selected:
            updated = s.style.copy()
            for key, value in changes.items():
                setattr(updated, key, value)
            after[s.id] = updated
        if any(before[sid] != after[sid] for sid in before):
            cmd = StyleChangeCommand(before, after, coalesce_key=coalesce_key)
            self._canvas.history.execute(cmd, self._canvas.document)
            self._canvas.emit('history-changed')
            self._canvas.queue_draw()

    def _on_color_clicked(self, _btn, color: str, is_fill: bool) -> None:
        if is_fill:
            self._apply_style_change(fill=color)
        else:
            self._apply_style_change(stroke=color)

    def _on_width_changed(self, scale: Gtk.Scale) -> None:
        self._apply_style_change(coalesce_key='stroke_width', stroke_width=scale.get_value())

    def _on_opacity_changed(self, scale: Gtk.Scale) -> None:
        self._apply_style_change(coalesce_key='opacity', opacity=scale.get_value())

    def _on_stroke_style_toggled(self, btn: Gtk.ToggleButton, st: StrokeStyle) -> None:
        if btn.get_active():
            self._apply_style_change(stroke_style=st)

    def _on_reorder_clicked(self, _btn, mode: str) -> None:
        ids = self._canvas.selected_ids
        if not ids:
            return
        doc = self._canvas.document
        before = doc.shape_order()
        if mode == 'front':
            after = doc.order_bring_to_front(ids)
        elif mode == 'back':
            after = doc.order_send_to_back(ids)
        elif mode == 'forward':
            after = doc.order_bring_forward(ids)
        else:
            after = doc.order_send_backward(ids)
        if after != before:
            self._canvas.history.execute(ReorderShapesCommand(before, after), doc)
            self._canvas.emit('history-changed')
            self._canvas.queue_draw()

    def sync_from_selection(self) -> None:
        selected = [s for s in self._canvas.document.shapes if s.id in self._canvas.selected_ids]
        style = selected[0].style if selected else self._canvas.active_style
        self._syncing = True
        try:
            self._width_scale.set_value(style.stroke_width)
            self._opacity_scale.set_value(style.opacity)
            btn = self._style_buttons.get(style.stroke_style)
            if btn is not None and not btn.get_active():
                btn.set_active(True)
            if style.rough and not self._sketch_btn.get_active():
                self._sketch_btn.set_active(True)
            elif not style.rough and not self._clean_btn.get_active():
                self._clean_btn.set_active(True)
        finally:
            self._syncing = False


def _section_label(text: str) -> Gtk.Label:
    lbl = Gtk.Label.new(text)
    lbl.set_halign(Gtk.Align.START)
    lbl.add_css_class('caption-heading')
    lbl.add_css_class('dim-label')
    return lbl


def _make_swatch_draw_func(color: str):
    from ..core.style import parse_hex_color

    rgba = parse_hex_color(color)

    def _draw(_area, cr, width, height):
        if rgba is None:
            cr.set_source_rgba(0.6, 0.6, 0.6, 0.7)
            cr.set_line_width(1.5)
            cr.move_to(2, height - 2)
            cr.line_to(width - 2, 2)
            cr.stroke()
            cr.rectangle(1, 1, width - 2, height - 2)
            cr.stroke()
        else:
            cr.set_source_rgba(*rgba)
            cr.rectangle(1, 1, width - 2, height - 2)
            cr.fill_preserve()
            cr.set_source_rgba(0.0, 0.0, 0.0, 0.25)
            cr.set_line_width(1.0)
            cr.stroke()

    return _draw
