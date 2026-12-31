# SPDX-License-Identifier: GPL-3.0-or-later
"""Floating context-aware properties inspector panel for styling and layers."""

import math

from gi.repository import Adw, GLib, Graphene, Gtk

from ..core.history import ReorderShapesCommand, StyleChangeCommand
from ..platform import format_shortcut
from ..core.style import (
    FALLBACK_ACCENT_RGBA,
    FILL_PALETTE,
    FONT_FAMILIES,
    STROKE_PALETTE,
    TEXT_SIZE_PRESETS,
    StrokeStyle,
    clamp_inspector_position,
    compute_active_choice,
    compute_active_swatch,
    compute_inspector_sections,
    effective_text_align,
    match_size_preset,
    parse_hex_color,
    resolve_swatch_color,
)

STROKE_PRESETS = STROKE_PALETTE
FILL_PRESETS = FILL_PALETTE
_RING_COLOR = FALLBACK_ACCENT_RGBA
INSPECTOR_WIDTH = 236


class PropertiesInspector(Gtk.Box):
    """Floating style and layer-order inspector bound to ``ChalkboardCanvas``."""

    def __init__(self, canvas, **kwargs):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0, **kwargs)
        self._canvas = canvas
        self._syncing = False
        self._has_content = False
        self._active_stroke: str | None = None
        self._active_fill: str | None = None
        self._stroke_swatches: list[tuple[str, Gtk.DrawingArea]] = []
        self._fill_swatches: list[tuple[str, Gtk.DrawingArea]] = []
        self._font_buttons: dict[str, Gtk.ToggleButton] = {}
        self._size_buttons: dict[str, Gtk.ToggleButton] = {}
        self._text_align_buttons: dict[str, Gtk.ToggleButton] = {}
        self.get_live_text = lambda: None
        self._sections: dict[str, list[Gtk.Widget]] = {}
        self._pos_x: float = 14.0
        self._pos_y: float = 14.0
        self._drag_origin: tuple[float, float] = (14.0, 14.0)
        self._drag_pointer_start: tuple[float, float] | None = None
        self._dragging_header: bool = False
        self._bottom_reserve: float = 74.0
        self._collapsed: bool = False

        self.add_css_class('chalkboard-dock')
        self.add_css_class('chalkboard-inspector')
        self.set_halign(Gtk.Align.START)
        self.set_valign(Gtk.Align.START)
        self.set_margin_start(14)
        self.set_margin_top(14)
        self.set_margin_bottom(74)
        self.set_size_request(INSPECTOR_WIDTH, -1)

        # Sticky header bar matching Table Schema (non-draggable, fixed top-left)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header.add_css_class('chalkboard-inspector-header')

        icon = Gtk.Image.new_from_icon_name('applications-graphics-symbolic')
        icon.add_css_class('dim-label')
        icon.set_pixel_size(14)

        title_lbl = Gtk.Label(label='Style', xalign=0.0, hexpand=True)
        title_lbl.add_css_class('chalkboard-inspector-title')

        self._collapse_btn = Gtk.Button.new_from_icon_name('pan-up-symbolic')
        self._collapse_btn.add_css_class('flat')
        self._collapse_btn.add_css_class('chalkboard-inspector-toggle')
        self._collapse_btn.set_tooltip_text('Collapse Inspector')
        self._collapse_btn.update_property([Gtk.AccessibleProperty.LABEL], ['Collapse Inspector'])
        self._collapse_btn.set_focus_on_click(False)
        self._collapse_btn.connect('clicked', lambda *_: self.toggle_collapsed())

        header.append(icon)
        header.append(title_lbl)
        header.append(self._collapse_btn)
        self.append(header)

        # Consume stray clicks on the inspector panel so canvas underneath never reacts
        click_sink = Gtk.GestureClick.new()
        click_sink.set_button(0)
        self.add_controller(click_sink)

        self._header_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        self._header_sep.add_css_class('chalkboard-inspector-sep')
        self.append(self._header_sep)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_propagate_natural_height(True)
        scroller.set_propagate_natural_width(False)
        scroller.set_vexpand(False)
        self._scroller = scroller
        self.append(scroller)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        inner.set_margin_start(10)
        inner.set_margin_end(10)
        inner.set_margin_top(10)
        inner.set_margin_bottom(10)
        scroller.set_child(inner)

        # Stroke color row
        stroke_lbl = _section_label('Stroke')
        stroke_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        stroke_box.set_homogeneous(True)
        for color, name in STROKE_PRESETS:
            btn, area = self._color_button(color, name, is_fill=False)
            self._stroke_swatches.append((color, area))
            stroke_box.append(btn)
        inner.append(stroke_lbl)
        inner.append(stroke_box)
        self._sections['stroke'] = [stroke_lbl, stroke_box]

        # Fill color row
        fill_lbl = _section_label('Fill')
        fill_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        fill_box.set_homogeneous(True)
        for color, name in FILL_PRESETS:
            btn, area = self._color_button(color, name, is_fill=True)
            self._fill_swatches.append((color, area))
            fill_box.append(btn)
        inner.append(fill_lbl)
        inner.append(fill_box)
        self._sections['fill'] = [fill_lbl, fill_box]

        # Stroke width (inline header + live readout + sleek slider)
        width_head, self._width_value_lbl = _value_header('Width', '2.0 px')
        self._width_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1.0, 14.0, 0.5)
        self._width_scale.set_draw_value(False)
        self._width_scale.set_value(2.0)
        self._width_scale.connect('value-changed', self._on_width_changed)
        inner.append(width_head)
        inner.append(self._width_scale)
        self._sections['stroke_width'] = [width_head, self._width_scale]

        # Stroke style (modern segmented track)
        style_lbl = _section_label('Line')
        style_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        style_box.add_css_class('chalkboard-seg')
        self._style_buttons: dict[StrokeStyle, Gtk.ToggleButton] = {}
        first = None
        for st, label in (
            (StrokeStyle.SOLID, 'Solid'),
            (StrokeStyle.DASHED, 'Dash'),
            (StrokeStyle.DOTTED, 'Dot'),
        ):
            btn = Gtk.ToggleButton.new_with_label(label)
            btn.set_hexpand(True)
            btn.set_focus_on_click(False)
            if first is None:
                first = btn
                btn.set_active(True)
            else:
                btn.set_group(first)
            btn.connect('toggled', self._on_stroke_style_toggled, st)
            self._style_buttons[st] = btn
            style_box.append(btn)
        inner.append(style_lbl)
        inner.append(style_box)
        self._sections['stroke_style'] = [style_lbl, style_box]

        # Rendering feel: Clean vs Sketchy
        rough_lbl = _section_label('Edges')
        rough_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        rough_box.add_css_class('chalkboard-seg')
        self._clean_btn = Gtk.ToggleButton.new_with_label('Clean')
        self._clean_btn.set_hexpand(True)
        self._clean_btn.set_focus_on_click(False)
        self._clean_btn.set_active(True)
        self._sketch_btn = Gtk.ToggleButton.new_with_label('Sketchy')
        self._sketch_btn.set_hexpand(True)
        self._sketch_btn.set_focus_on_click(False)
        self._sketch_btn.set_group(self._clean_btn)
        self._clean_btn.connect('toggled', lambda b: self._apply_style_change(rough=False) if b.get_active() else None)
        self._sketch_btn.connect('toggled', lambda b: self._apply_style_change(rough=True) if b.get_active() else None)
        rough_box.append(self._clean_btn)
        rough_box.append(self._sketch_btn)
        inner.append(rough_lbl)
        inner.append(rough_box)
        self._sections['rough'] = [rough_lbl, rough_box]

        # Text options: Font, Size, Horizontal Alignment (focus_on_click=False keeps inline editor open)
        text_sep = _group_sep()
        text_lbl = _section_label('Text')
        font_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        font_box.add_css_class('chalkboard-seg')
        for key, label in FONT_FAMILIES:
            btn = Gtk.ToggleButton.new_with_label(label)
            btn.set_hexpand(True)
            btn.set_focus_on_click(False)
            btn.set_tooltip_text(f'Font: {label}')
            btn.update_property([Gtk.AccessibleProperty.LABEL], [f'Font: {label}'])
            btn.connect('clicked', self._on_font_clicked, key)
            self._font_buttons[key] = btn
            font_box.append(btn)

        size_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        size_box.add_css_class('chalkboard-seg')
        for label, size_val in TEXT_SIZE_PRESETS:
            btn = Gtk.ToggleButton.new_with_label(label)
            btn.set_hexpand(True)
            btn.set_focus_on_click(False)
            btn.set_tooltip_text(f'Text Size: {label}')
            btn.update_property([Gtk.AccessibleProperty.LABEL], [f'Text Size: {label}'])
            btn.connect('clicked', self._on_size_clicked, size_val)
            self._size_buttons[label] = btn
            size_box.append(btn)

        text_align_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        text_align_box.add_css_class('chalkboard-seg')
        for icon, tip, align_val in (
            ('format-justify-left-symbolic', 'Align Text Left', 'left'),
            ('format-justify-center-symbolic', 'Align Text Center', 'center'),
            ('format-justify-right-symbolic', 'Align Text Right', 'right'),
        ):
            btn = Gtk.ToggleButton()
            btn.set_icon_name(icon)
            btn.set_hexpand(True)
            btn.set_focus_on_click(False)
            btn.set_tooltip_text(tip)
            btn.update_property([Gtk.AccessibleProperty.LABEL], [tip])
            btn.connect('clicked', self._on_text_align_clicked, align_val)
            self._text_align_buttons[align_val] = btn
            text_align_box.append(btn)

        inner.append(text_sep)
        inner.append(text_lbl)
        inner.append(font_box)
        inner.append(size_box)
        inner.append(text_align_box)
        self._sections['text_options'] = [text_sep, text_lbl, font_box, size_box, text_align_box]

        # Opacity (inline header + live percentage readout)
        op_sep = _group_sep()
        opacity_head, self._opacity_value_lbl = _value_header('Opacity', '100%')
        self._opacity_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.1, 1.0, 0.05)
        self._opacity_scale.set_draw_value(False)
        self._opacity_scale.set_value(1.0)
        self._opacity_scale.connect('value-changed', self._on_opacity_changed)
        inner.append(op_sep)
        inner.append(opacity_head)
        inner.append(self._opacity_scale)
        self._sections['opacity'] = [op_sep, opacity_head, self._opacity_scale]

        # Layer ordering
        layer_lbl = _section_label('Layers')
        layer_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        layer_box.add_css_class('chalkboard-seg')
        for icon, tip, mode in (
            ('go-bottom-symbolic', f"Send to Back ({format_shortcut('[', shift=True)})", 'back'),
            ('go-down-symbolic', f"Send Backward ({format_shortcut('[')})", 'backward'),
            ('go-up-symbolic', f"Bring Forward ({format_shortcut(']')})", 'forward'),
            ('go-top-symbolic', f"Bring to Front ({format_shortcut(']', shift=True)})", 'front'),
        ):
            btn = Gtk.Button.new_from_icon_name(icon)
            btn.set_tooltip_text(tip)
            btn.update_property([Gtk.AccessibleProperty.LABEL], [tip])
            btn.set_hexpand(True)
            btn.connect('clicked', self._on_reorder_clicked, mode)
            layer_box.append(btn)
        inner.append(layer_lbl)
        inner.append(layer_box)
        self._sections['layers'] = [layer_lbl, layer_box]

        # Align
        align_lbl = _section_label('Align')
        align_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        align_box.add_css_class('chalkboard-seg')
        for tip, mode in (
            ('Align Left', 'left'),
            ('Align Center Horizontally', 'center_x'),
            ('Align Right', 'right'),
            ('Align Top', 'top'),
            ('Align Middle Vertically', 'center_y'),
            ('Align Bottom', 'bottom'),
        ):
            btn = _symbolic_icon_button(_make_align_icon_draw_func(mode), tip)
            btn.connect('clicked', lambda _b, m=mode: self._canvas.align_selected(m))
            align_box.append(btn)
        inner.append(align_lbl)
        inner.append(align_box)
        self._sections['align'] = [align_lbl, align_box]

        # Distribute
        dist_lbl = _section_label('Distribute')
        dist_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        dist_box.add_css_class('chalkboard-seg')
        for tip, axis in (
            ('Distribute Horizontally', 'h'),
            ('Distribute Vertically', 'v'),
        ):
            btn = _symbolic_icon_button(_make_distribute_icon_draw_func(axis), tip)
            btn.connect('clicked', lambda _b, a=axis: self._canvas.distribute_selected(a))
            dist_box.append(btn)
        inner.append(dist_lbl)
        inner.append(dist_box)
        self._sections['distribute'] = [dist_lbl, dist_box]

        self._style_manager = Adw.StyleManager.get_default()
        self._style_manager.connect('notify::dark', lambda *_: self._redraw_swatches())
        self._style_manager.connect('notify::accent-color', lambda *_: self._redraw_swatches())
        self.sync_from_selection()

    @property
    def has_content(self) -> bool:
        return self._has_content

    @property
    def collapsed(self) -> bool:
        return self._collapsed

    def set_bottom_reserve(self, reserve: float) -> None:
        self._bottom_reserve = reserve
        self.set_margin_bottom(int(round(reserve)))
        self.reclamp_to_viewport()

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = bool(collapsed)
        self._scroller.set_visible(not self._collapsed)
        self._header_sep.set_visible(not self._collapsed)
        if self._collapsed:
            self._collapse_btn.set_icon_name('pan-down-symbolic')
            self._collapse_btn.set_tooltip_text('Expand Inspector')
            self._collapse_btn.update_property([Gtk.AccessibleProperty.LABEL], ['Expand Inspector'])
        else:
            self._collapse_btn.set_icon_name('pan-up-symbolic')
            self._collapse_btn.set_tooltip_text('Collapse Inspector')
            self._collapse_btn.update_property([Gtk.AccessibleProperty.LABEL], ['Collapse Inspector'])
        self.reclamp_to_viewport()
        GLib.idle_add(self._idle_reclamp)

    def _idle_reclamp(self) -> bool:
        self.reclamp_to_viewport()
        return False

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self._collapsed)

    def _pointer_in_parent(self, widget: Gtk.Widget, lx: float, ly: float) -> tuple[float, float] | None:
        parent = self.get_parent()
        if parent is None:
            return None
        pt = Graphene.Point()
        pt.init(lx, ly)
        ok, mapped = widget.compute_point(parent, pt)
        if not ok:
            return None
        return (float(mapped.x), float(mapped.y))

    def _is_point_in_collapse_btn(self, header: Gtk.Box, sx: float, sy: float) -> bool:
        pt = Graphene.Point()
        pt.init(sx, sy)
        ok, mapped = header.compute_point(self._collapse_btn, pt)
        if not ok:
            return False
        w = self._collapse_btn.get_width()
        h = self._collapse_btn.get_height()
        return 0.0 <= mapped.x <= w and 0.0 <= mapped.y <= h

    def _on_header_drag_begin(self, _gesture, sx: float, sy: float, header: Gtk.Box) -> None:
        if self._is_point_in_collapse_btn(header, sx, sy):
            self._dragging_header = False
            self._drag_pointer_start = None
            return
        self._drag_origin = (self._pos_x, self._pos_y)
        self._drag_pointer_start = self._pointer_in_parent(header, sx, sy)
        self._dragging_header = self._drag_pointer_start is not None
        if self._dragging_header:
            header.set_cursor_from_name('grabbing')

    def _on_header_drag_update(
        self,
        gesture: Gtk.GestureDrag,
        _offset_x: float,
        _offset_y: float,
        header: Gtk.Box,
    ) -> None:
        if not self._dragging_header or self._drag_pointer_start is None:
            return
        ok, lx, ly = gesture.get_point(gesture.get_current_sequence())
        if not ok:
            return
        cur = self._pointer_in_parent(header, lx, ly)
        if cur is None:
            return
        dx = cur[0] - self._drag_pointer_start[0]
        dy = cur[1] - self._drag_pointer_start[1]
        self._apply_position(self._drag_origin[0] + dx, self._drag_origin[1] + dy)

    def _on_header_drag_end(self, _gesture, *_args) -> None:
        header = _args[-1] if _args else None
        self._dragging_header = False
        self._drag_pointer_start = None
        if header is not None:
            header.set_cursor_from_name('grab')

    def _apply_position(self, x: float, y: float) -> None:
        vw = float(self._canvas.get_width())
        vh = float(self._canvas.get_height())
        _min_w, nat_w, _, _ = self.measure(Gtk.Orientation.HORIZONTAL, -1)
        pw = float(max(INSPECTOR_WIDTH, nat_w, self.get_width()))
        _min_h, nat_h, _, _ = self.measure(Gtk.Orientation.VERTICAL, int(pw))
        ph = float(max(self.get_height(), nat_h))
        if self._collapsed:
            ph = float(max(nat_h, 40))
        cx, cy = clamp_inspector_position(
            x,
            y,
            pw,
            ph,
            vw,
            vh,
            margin=14.0,
            bottom_reserve=self._bottom_reserve,
        )
        self._pos_x = float(cx)
        self._pos_y = float(cy)
        self.set_margin_start(cx)
        self.set_margin_top(cy)

    def reclamp_to_viewport(self) -> None:
        self._pos_x = 14.0
        self._pos_y = 14.0
        self.set_margin_start(14)
        self.set_margin_top(14)

    def _color_button(self, color: str, name: str, *, is_fill: bool) -> tuple[Gtk.Button, Gtk.DrawingArea]:
        btn = Gtk.Button()
        btn.add_css_class('chalkboard-inspector-swatch')
        btn.set_tooltip_text(name)
        btn.update_property([Gtk.AccessibleProperty.LABEL], [f'{"Fill" if is_fill else "Stroke"}: {name}'])
        btn.set_hexpand(True)
        btn.set_size_request(26, 26)
        swatch = Gtk.DrawingArea()
        swatch.set_content_width(24)
        swatch.set_content_height(24)
        swatch.set_halign(Gtk.Align.CENTER)
        swatch.set_valign(Gtk.Align.CENTER)
        swatch.set_draw_func(self._make_swatch_draw_func(color, is_fill=is_fill))
        btn.set_child(swatch)
        btn.connect('clicked', self._on_color_clicked, color, is_fill)
        return btn, swatch

    def _make_swatch_draw_func(self, color: str, *, is_fill: bool):
        normalized = color.strip().lower()

        def _draw(_area, cr, width, height):
            dark = self._style_manager.get_dark()
            display_hex = color if is_fill else resolve_swatch_color(color, dark)
            rgba = parse_hex_color(display_hex)
            active = self._active_fill if is_fill else self._active_stroke
            is_active = active is not None and active == normalized

            cx = width / 2.0
            cy = height / 2.0
            dot_r = min(width, height) / 2.0 - 4.0

            if is_active:
                accent = self._style_manager.get_accent_color_rgba()
                ring = (accent.red, accent.green, accent.blue, 1.0) if accent is not None else _RING_COLOR
                cr.set_source_rgba(*ring)
                cr.set_line_width(1.8)
                cr.arc(cx, cy, dot_r + 2.8, 0.0, 2.0 * math.pi)
                cr.stroke()

            if rgba is None:
                cr.set_source_rgba(0.62, 0.62, 0.66, 0.72)
                cr.set_line_width(1.3)
                cr.arc(cx, cy, dot_r, 0.0, 2.0 * math.pi)
                cr.stroke()
                d = dot_r * 0.68
                cr.move_to(cx - d, cy + d)
                cr.line_to(cx + d, cy - d)
                cr.stroke()
            else:
                cr.set_source_rgba(*rgba)
                cr.arc(cx, cy, dot_r, 0.0, 2.0 * math.pi)
                cr.fill_preserve()
                border_alpha = 0.25 if not dark else 0.35
                border_rgb = (0.0, 0.0, 0.0) if not dark else (1.0, 1.0, 1.0)
                cr.set_source_rgba(*border_rgb, border_alpha)
                cr.set_line_width(0.8)
                cr.stroke()

        return _draw

    def _redraw_swatches(self) -> None:
        for _color, area in self._stroke_swatches:
            area.queue_draw()
        for _color, area in self._fill_swatches:
            area.queue_draw()

    def _apply_style_change(self, *, coalesce_key: str | None = None, **changes) -> None:
        if self._syncing:
            return
        for key, value in changes.items():
            setattr(self._canvas.active_style, key, value)

        selected = [s for s in self._canvas.document.shapes if s.id in self._canvas.selected_ids]
        if not selected:
            self._update_active_swatches([])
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
        self._update_active_swatches([self._canvas.document.get_shape(s.id) or s for s in selected])

    def _update_active_swatches(self, selected: list) -> None:
        self._active_stroke = compute_active_swatch(
            [s.style.stroke for s in selected],
            self._canvas.active_style.stroke,
        )
        self._active_fill = compute_active_swatch(
            [s.style.fill for s in selected],
            self._canvas.active_style.fill,
        )
        self._redraw_swatches()

    def _on_font_clicked(self, _btn: Gtk.ToggleButton, family: str) -> None:
        if self._syncing:
            return
        self._canvas.apply_text_options(font_family=family, live_text=self.get_live_text())
        self.sync_from_selection()

    def _on_size_clicked(self, _btn: Gtk.ToggleButton, size_val: float) -> None:
        if self._syncing:
            return
        self._canvas.apply_text_options(font_size=size_val, live_text=self.get_live_text())
        self.sync_from_selection()

    def _on_text_align_clicked(self, _btn: Gtk.ToggleButton, align_val: str) -> None:
        if self._syncing:
            return
        self._canvas.apply_text_options(text_align=align_val, live_text=self.get_live_text())
        self.sync_from_selection()

    def _on_color_clicked(self, _btn, color: str, is_fill: bool) -> None:
        if is_fill:
            self._apply_style_change(fill=color)
        else:
            self._apply_style_change(stroke=color)

    def _on_width_changed(self, scale: Gtk.Scale) -> None:
        val = scale.get_value()
        self._width_value_lbl.set_text(f'{val:.1f} px')
        self._apply_style_change(coalesce_key='stroke_width', stroke_width=val)

    def _on_opacity_changed(self, scale: Gtk.Scale) -> None:
        val = scale.get_value()
        self._opacity_value_lbl.set_text(f'{int(round(val * 100))}%')
        self._apply_style_change(coalesce_key='opacity', opacity=val)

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

    def sync_from_selection(self, *, force_open: bool = False) -> None:
        selected = [s for s in self._canvas.document.shapes if s.id in self._canvas.selected_ids]
        editing_id = self._canvas.editing_shape_id
        editing = editing_id is not None
        has_text = any(bool(s.text) for s in selected)
        sections = compute_inspector_sections(
            self._canvas.active_tool.value,
            [s.type.value for s in selected],
            has_text=has_text,
            editing=editing,
            force_open=force_open,
        )
        self._has_content = sections.visible
        for name, widgets in self._sections.items():
            show = bool(getattr(sections, name))
            for widget in widgets:
                widget.set_visible(show)

        text_targets = list(selected)
        if editing_id:
            edited = self._canvas.document.get_shape(editing_id)
            if edited is not None and edited not in text_targets:
                text_targets.append(edited)

        if text_targets:
            active_family = compute_active_choice([s.font_family for s in text_targets])
            active_size = compute_active_choice([match_size_preset(s.font_size) for s in text_targets])
            active_align = compute_active_choice(
                [effective_text_align(s.type.value, s.text_align) for s in text_targets]
            )
        else:
            active_family = self._canvas.active_font_family
            active_size = match_size_preset(self._canvas.active_font_size)
            active_align = self._canvas.active_text_align or (
                'left' if self._canvas.active_tool.value == 'text' else 'center'
            )

        style = selected[0].style if selected else self._canvas.active_style
        self._syncing = True
        try:
            self._width_scale.set_value(style.stroke_width)
            self._width_value_lbl.set_text(f'{style.stroke_width:.1f} px')
            self._opacity_scale.set_value(style.opacity)
            self._opacity_value_lbl.set_text(f'{int(round(style.opacity * 100))}%')
            btn = self._style_buttons.get(style.stroke_style)
            if btn is not None and not btn.get_active():
                btn.set_active(True)
            if style.rough and not self._sketch_btn.get_active():
                self._sketch_btn.set_active(True)
            elif not style.rough and not self._clean_btn.get_active():
                self._clean_btn.set_active(True)
            for key, fbtn in self._font_buttons.items():
                fbtn.set_active(key == active_family)
            for label, sbtn in self._size_buttons.items():
                sbtn.set_active(label == active_size)
            for align_val, abtn in self._text_align_buttons.items():
                abtn.set_active(align_val == active_align)
            self._update_active_swatches(selected)
        finally:
            self._syncing = False


def _section_label(text: str) -> Gtk.Label:
    lbl = Gtk.Label.new(text)
    lbl.set_halign(Gtk.Align.START)
    lbl.set_margin_top(2)
    lbl.add_css_class('chalkboard-inspector-label')
    return lbl


def _value_header(text: str, value: str) -> tuple[Gtk.Box, Gtk.Label]:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    row.set_margin_top(2)
    lbl = Gtk.Label.new(text)
    lbl.set_halign(Gtk.Align.START)
    lbl.set_hexpand(True)
    lbl.add_css_class('chalkboard-inspector-label')
    val = Gtk.Label.new(value)
    val.set_halign(Gtk.Align.END)
    val.add_css_class('chalkboard-inspector-value')
    row.append(lbl)
    row.append(val)
    return row, val


def _group_sep() -> Gtk.Separator:
    sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
    sep.add_css_class('chalkboard-inspector-sep')
    sep.set_margin_top(3)
    sep.set_margin_bottom(1)
    return sep


def _symbolic_icon_button(draw_func, tooltip: str) -> Gtk.Button:
    btn = Gtk.Button()
    btn.set_tooltip_text(tooltip)
    btn.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
    btn.set_hexpand(True)
    area = Gtk.DrawingArea()
    area.set_content_width(16)
    area.set_content_height(16)
    area.set_halign(Gtk.Align.CENTER)
    area.set_valign(Gtk.Align.CENTER)
    area.set_draw_func(draw_func)
    btn.set_child(area)
    return btn


def _set_fg(area: Gtk.DrawingArea, cr) -> None:
    color = area.get_color()
    cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)


def _make_align_icon_draw_func(mode: str):
    def _draw(area, cr, _w, _h):
        _set_fg(area, cr)
        cr.set_line_width(1.5)
        if mode == 'left':
            cr.move_to(2.25, 1.5)
            cr.line_to(2.25, 14.5)
            cr.stroke()
            cr.rectangle(4.5, 3.5, 9.0, 3.5)
            cr.rectangle(4.5, 9.0, 5.5, 3.5)
            cr.fill()
        elif mode == 'center_x':
            cr.move_to(8.0, 1.5)
            cr.line_to(8.0, 14.5)
            cr.stroke()
            cr.rectangle(3.0, 3.5, 10.0, 3.5)
            cr.rectangle(5.0, 9.0, 6.0, 3.5)
            cr.fill()
        elif mode == 'right':
            cr.move_to(13.75, 1.5)
            cr.line_to(13.75, 14.5)
            cr.stroke()
            cr.rectangle(2.5, 3.5, 9.0, 3.5)
            cr.rectangle(6.0, 9.0, 5.5, 3.5)
            cr.fill()
        elif mode == 'top':
            cr.move_to(1.5, 2.25)
            cr.line_to(14.5, 2.25)
            cr.stroke()
            cr.rectangle(3.5, 4.5, 3.5, 9.0)
            cr.rectangle(9.0, 4.5, 3.5, 5.5)
            cr.fill()
        elif mode == 'center_y':
            cr.move_to(1.5, 8.0)
            cr.line_to(14.5, 8.0)
            cr.stroke()
            cr.rectangle(3.5, 3.0, 3.5, 10.0)
            cr.rectangle(9.0, 5.0, 3.5, 6.0)
            cr.fill()
        elif mode == 'bottom':
            cr.move_to(1.5, 13.75)
            cr.line_to(14.5, 13.75)
            cr.stroke()
            cr.rectangle(3.5, 2.5, 3.5, 9.0)
            cr.rectangle(9.0, 6.0, 3.5, 5.5)
            cr.fill()

    return _draw


def _make_distribute_icon_draw_func(axis: str):
    def _draw(area, cr, _w, _h):
        _set_fg(area, cr)
        cr.set_line_width(1.5)
        if axis == 'h':
            cr.move_to(2.25, 2.0)
            cr.line_to(2.25, 14.0)
            cr.move_to(13.75, 2.0)
            cr.line_to(13.75, 14.0)
            cr.stroke()
            cr.rectangle(5.75, 4.0, 4.5, 8.0)
            cr.fill()
        else:
            cr.move_to(2.0, 2.25)
            cr.line_to(14.0, 2.25)
            cr.move_to(2.0, 13.75)
            cr.line_to(14.0, 13.75)
            cr.stroke()
            cr.rectangle(4.0, 5.75, 8.0, 4.5)
            cr.fill()

    return _draw
