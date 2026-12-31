# SPDX-License-Identifier: GPL-3.0-or-later
"""Dedicated floating right-side Table Schema panel for database Table shapes."""

from gi.repository import Gdk, GLib, Gtk

from ..core.shape import (
    TABLE_HEADER_H,
    TABLE_KEY_OPTIONS,
    TABLE_ROW_H,
    TABLE_TYPE_PRESETS,
    ShapeType,
)

SCHEMA_PANEL_WIDTH = 292
_KEY_LABELS = ('—', 'PK', 'FK', 'UQ')


class TableSchemaPanel(Gtk.Box):
    """Floating right-side panel with pinned header, table name, and sticky Add field footer."""

    def __init__(self, canvas, *, on_changed=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._canvas = canvas
        self._on_changed = on_changed
        self._shape_id: str | None = None
        self._schema_key: tuple | None = None
        self._syncing = False
        self._collapsed = False
        self._row_cards: list[Gtk.Box] = []
        self._row_name_entries: list[Gtk.Entry] = []
        self._active_row: int = -1

        self.add_css_class('chalkboard-dock')
        self.add_css_class('chalkboard-schema-panel')
        self.set_halign(Gtk.Align.END)
        self.set_valign(Gtk.Align.START)
        self.set_margin_end(14)
        self.set_margin_top(14)
        self.set_margin_bottom(74)
        self.set_size_request(SCHEMA_PANEL_WIDTH, -1)
        self.set_visible(False)

        # Absorb stray clicks so the canvas underneath never reacts
        click_sink = Gtk.GestureClick.new()
        click_sink.set_button(0)
        self.add_controller(click_sink)

        key_ctrl = Gtk.EventControllerKey.new()
        key_ctrl.connect('key-pressed', self._on_key_pressed)
        self.add_controller(key_ctrl)

        # Pinned header bar
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header.add_css_class('chalkboard-inspector-header')

        icon = Gtk.Image.new_from_icon_name('view-grid-symbolic')
        icon.add_css_class('dim-label')
        icon.set_pixel_size(14)

        title_lbl = Gtk.Label(label='Table Schema', xalign=0.0, hexpand=True)
        title_lbl.add_css_class('chalkboard-inspector-title')

        self._count_lbl = Gtk.Label(label='1 field')
        self._count_lbl.add_css_class('chalkboard-schema-count')

        self._collapse_btn = Gtk.Button.new_from_icon_name('pan-up-symbolic')
        self._collapse_btn.add_css_class('flat')
        self._collapse_btn.add_css_class('chalkboard-inspector-toggle')
        self._collapse_btn.set_tooltip_text('Collapse Table Schema')
        self._collapse_btn.update_property([Gtk.AccessibleProperty.LABEL], ['Collapse Table Schema'])
        self._collapse_btn.set_focus_on_click(False)
        self._collapse_btn.connect('clicked', lambda *_: self.set_collapsed(not self._collapsed))

        header.append(icon)
        header.append(title_lbl)
        header.append(self._count_lbl)
        header.append(self._collapse_btn)
        self.append(header)

        self._body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.append(self._body)

        top_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        top_sep.add_css_class('chalkboard-inspector-sep')
        self._body.append(top_sep)

        # Pinned Table Name section (never scrolls away)
        name_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        name_wrap.set_margin_start(10)
        name_wrap.set_margin_end(10)
        name_wrap.set_margin_top(9)
        name_wrap.set_margin_bottom(8)

        name_lbl = Gtk.Label(label='Table Name', xalign=0.0)
        name_lbl.add_css_class('chalkboard-inspector-label')

        self._title_entry = Gtk.Entry()
        self._title_entry.set_placeholder_text('table_name')
        self._title_entry.update_property([Gtk.AccessibleProperty.LABEL], ['Table Name'])
        self._title_entry.connect('changed', self._on_title_changed)
        self._title_entry.connect('activate', lambda *_: self.focus_row(0, select_all=True))

        name_wrap.append(name_lbl)
        name_wrap.append(self._title_entry)
        self._body.append(name_wrap)

        mid_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        mid_sep.add_css_class('chalkboard-inspector-sep')
        self._body.append(mid_sep)

        # Fields header
        fields_lbl = Gtk.Label(label='Fields', xalign=0.0)
        fields_lbl.add_css_class('chalkboard-inspector-label')
        fields_lbl.set_margin_start(10)
        fields_lbl.set_margin_end(10)
        fields_lbl.set_margin_top(8)
        fields_lbl.set_margin_bottom(4)
        self._body.append(fields_lbl)

        # Scrollable field cards list
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_propagate_natural_height(True)
        scroller.set_propagate_natural_width(False)
        scroller.set_vexpand(True)
        self._scroller = scroller

        self._rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._rows_box.set_margin_start(10)
        self._rows_box.set_margin_end(10)
        self._rows_box.set_margin_top(2)
        self._rows_box.set_margin_bottom(8)
        scroller.set_child(self._rows_box)
        self._body.append(scroller)

        # Sticky bottom footer (ALWAYS pinned — never jumps or scrolls away)
        foot_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        foot_sep.add_css_class('chalkboard-inspector-sep')
        self._body.append(foot_sep)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        footer.add_css_class('chalkboard-schema-footer')

        add_btn = Gtk.Button()
        add_btn.add_css_class('chalkboard-table-add-btn')
        add_btn.set_hexpand(True)
        add_content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        add_content.set_halign(Gtk.Align.CENTER)
        add_icon = Gtk.Image.new_from_icon_name('list-add-symbolic')
        add_icon.set_pixel_size(14)
        add_lbl = Gtk.Label(label='Add field')
        add_content.append(add_icon)
        add_content.append(add_lbl)
        add_btn.set_child(add_content)
        add_btn.set_tooltip_text('Add a new field (Enter on last row)')
        add_btn.update_property([Gtk.AccessibleProperty.LABEL], ['Add field'])
        add_btn.connect('clicked', lambda *_: self.add_field_and_focus())
        footer.append(add_btn)
        self._body.append(footer)

    @property
    def shape_id(self) -> str | None:
        return self._shape_id

    @property
    def has_target(self) -> bool:
        return self._shape_id is not None

    def set_bottom_reserve(self, reserve: int) -> None:
        self.set_margin_bottom(reserve)

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = bool(collapsed)
        self._body.set_visible(not self._collapsed)
        if self._collapsed:
            self._collapse_btn.set_icon_name('pan-down-symbolic')
            self._collapse_btn.set_tooltip_text('Expand Table Schema')
            self._collapse_btn.update_property([Gtk.AccessibleProperty.LABEL], ['Expand Table Schema'])
        else:
            self._collapse_btn.set_icon_name('pan-up-symbolic')
            self._collapse_btn.set_tooltip_text('Collapse Table Schema')
            self._collapse_btn.update_property([Gtk.AccessibleProperty.LABEL], ['Collapse Table Schema'])

    def sync_from_selection(self) -> None:
        selected = [s for s in self._canvas.document.shapes if s.id in self._canvas.selected_ids]
        if len(selected) == 1 and selected[0].type == ShapeType.TABLE:
            tbl = selected[0]
            self._shape_id = tbl.id
            n = len(tbl.table_columns)
            self._count_lbl.set_text(f'{n} field' if n == 1 else f'{n} fields')
            key = (
                tbl.id,
                tbl.table_title,
                tuple((c.get('name', ''), c.get('type', ''), c.get('key', '')) for c in tbl.table_columns),
            )
            if key != self._schema_key:
                self._schema_key = key
                self._rebuild_rows(tbl)
        else:
            had = self._shape_id is not None
            self._shape_id = None
            self._schema_key = None
            self._set_active_row(-1)
            if had:
                self._canvas.queue_draw()

    def _set_active_row(self, row_index: int) -> None:
        self._active_row = row_index
        if self._shape_id is not None and 0 <= row_index < len(self._row_cards):
            self._canvas.editing_table_row = (self._shape_id, row_index)
        else:
            self._canvas.editing_table_row = None
        for idx, card in enumerate(self._row_cards):
            if idx == row_index:
                card.add_css_class('is-active')
            else:
                card.remove_css_class('is-active')
        self._canvas.queue_draw()

    def focus_row(self, row_index: int, *, select_all: bool = True) -> None:
        if not self._shape_id:
            return
        self.set_collapsed(False)
        if not (0 <= row_index < len(self._row_name_entries)):
            return
        self._set_active_row(row_index)
        self._ensure_canvas_row_visible(self._shape_id, row_index)

        def _do_focus() -> bool:
            if 0 <= row_index < len(self._row_name_entries):
                entry = self._row_name_entries[row_index]
                entry.grab_focus()
                if select_all:
                    entry.select_region(0, -1)
                adj = self._scroller.get_vadjustment()
                if adj is not None and row_index == len(self._row_name_entries) - 1:
                    adj.set_value(adj.get_upper())
            return False

        GLib.idle_add(_do_focus)

    def add_field_and_focus(self) -> None:
        if not self._shape_id:
            return
        sid = self._shape_id
        new_idx = self._canvas.add_table_column(sid)
        if new_idx >= 0:
            self.sync_from_selection()
            self._emit_changed()
            self.focus_row(new_idx, select_all=True)

    def _ensure_canvas_row_visible(self, shape_id: str, row_index: int) -> None:
        shape = self._canvas.document.get_shape(shape_id)
        if shape is None:
            return
        x1, y1, _x2, _y2 = shape.normalized_bounds()
        row_bottom_wy = y1 + TABLE_HEADER_H + (row_index + 1) * TABLE_ROW_H
        cam = self._canvas.camera
        _sx, row_sy = cam.world_to_screen(x1, row_bottom_wy)
        vh = float(self._canvas.get_height())
        if vh <= 0:
            return
        safe_bottom = vh - 120.0
        if row_sy > safe_bottom:
            cam.y += (row_sy - safe_bottom) / max(cam.zoom, 1e-6)
            self._canvas.emit('camera-changed')
            self._canvas.queue_draw()

    def _emit_changed(self) -> None:
        if self._on_changed is not None:
            self._on_changed()

    def _update_schema_key(self, shape, cols: list[dict[str, str]], title: str | None = None) -> None:
        eff_title = shape.table_title if title is None else title
        self._schema_key = (
            shape.id,
            eff_title,
            tuple((c.get('name', ''), c.get('type', ''), c.get('key', '')) for c in cols),
        )
        n = len(cols)
        self._count_lbl.set_text(f'{n} field' if n == 1 else f'{n} fields')

    def _on_title_changed(self, entry: Gtk.Entry) -> None:
        if self._syncing or not self._shape_id:
            return
        shape = self._canvas.document.get_shape(self._shape_id)
        if shape is None:
            return
        title = entry.get_text()
        self._update_schema_key(shape, shape.table_columns, title=title)
        self._canvas.update_table_schema(self._shape_id, table_title=title)

    def _on_col_edited(self, idx: int, field_name: str, value: str) -> None:
        if self._syncing or not self._shape_id:
            return
        shape = self._canvas.document.get_shape(self._shape_id)
        if shape is None or idx >= len(shape.table_columns):
            return
        cols = [dict(c) for c in shape.table_columns]
        cols[idx][field_name] = value
        self._update_schema_key(shape, cols)
        self._canvas.update_table_schema(self._shape_id, table_columns=cols)

    def _on_col_moved(self, idx: int, delta: int) -> None:
        if not self._shape_id:
            return
        shape = self._canvas.document.get_shape(self._shape_id)
        if shape is None:
            return
        target = idx + delta
        if not (0 <= target < len(shape.table_columns)):
            return
        cols = [dict(c) for c in shape.table_columns]
        cols[idx], cols[target] = cols[target], cols[idx]
        self._canvas.update_table_schema(self._shape_id, table_columns=cols)
        self.sync_from_selection()
        self.focus_row(target, select_all=False)

    def _on_col_deleted(self, idx: int) -> None:
        if not self._shape_id:
            return
        shape = self._canvas.document.get_shape(self._shape_id)
        if shape is None or len(shape.table_columns) <= 1:
            return
        cols = [dict(c) for i, c in enumerate(shape.table_columns) if i != idx]
        self._canvas.update_table_schema(self._shape_id, table_columns=cols)
        self.sync_from_selection()
        self._set_active_row(min(idx, len(cols) - 1))

    def _on_advance(self, idx: int) -> None:
        if not self._shape_id:
            return
        shape = self._canvas.document.get_shape(self._shape_id)
        if shape is None:
            return
        if idx + 1 < len(shape.table_columns):
            self.focus_row(idx + 1, select_all=True)
        else:
            self.add_field_and_focus()

    def _on_key_pressed(self, _ctrl, keyval: int, _keycode: int, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            self._set_active_row(-1)
            self._canvas.grab_focus()
            return True
        return False

    def _make_type_picker(self, type_entry: Gtk.Entry) -> Gtk.MenuButton:
        btn = Gtk.MenuButton()
        btn.set_icon_name('pan-down-symbolic')
        btn.add_css_class('flat')
        btn.add_css_class('chalkboard-type-picker-btn')
        btn.set_tooltip_text('Choose SQL type')
        btn.update_property([Gtk.AccessibleProperty.LABEL], ['Choose SQL type'])

        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_margin_start(4)
        box.set_margin_end(4)
        box.set_margin_top(4)
        box.set_margin_bottom(4)
        for tname in TABLE_TYPE_PRESETS:
            item = Gtk.Button(label=tname)
            item.add_css_class('flat')
            item.add_css_class('chalkboard-type-menu-item')
            item.set_halign(Gtk.Align.FILL)
            item.connect(
                'clicked',
                lambda _b, t=tname, e=type_entry, p=pop: (
                    p.popdown(),
                    e.set_text(t),
                    e.grab_focus(),
                    e.set_position(-1),
                ),
            )
            box.append(item)
        pop.set_child(box)
        btn.set_popover(pop)
        return btn

    def _style_key_dropdown(self, dd: Gtk.DropDown, key: str) -> None:
        for cls in ('is-pk', 'is-fk', 'is-uq'):
            dd.remove_css_class(cls)
        if key:
            dd.add_css_class(f'is-{key.lower()}')

    def _rebuild_rows(self, shape) -> None:
        self._syncing = True
        try:
            child = self._rows_box.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self._rows_box.remove(child)
                child = nxt
            self._row_cards.clear()
            self._row_name_entries.clear()

            if self._title_entry.get_text() != shape.table_title:
                self._title_entry.set_text(shape.table_title)

            total = len(shape.table_columns)
            for idx, col in enumerate(shape.table_columns):
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
                card.add_css_class('chalkboard-table-row')
                card.add_css_class('chalkboard-schema-card')
                if idx == self._active_row:
                    card.add_css_class('is-active')

                # Top line: column name + reorder + delete
                top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
                name_entry = Gtk.Entry()
                name_entry.set_hexpand(True)
                name_entry.set_width_chars(10)
                name_entry.set_placeholder_text('column_name')
                name_entry.set_text(str(col.get('name', '')))
                name_entry.update_property([Gtk.AccessibleProperty.LABEL], [f'Field {idx + 1} name'])
                name_entry.connect('changed', lambda e, i=idx: self._on_col_edited(i, 'name', e.get_text()))
                name_entry.connect('activate', lambda _e, i=idx: self._on_advance(i))
                focus_n = Gtk.EventControllerFocus.new()
                focus_n.connect('enter', lambda _c, i=idx: self._set_active_row(i))
                name_entry.add_controller(focus_n)

                up_btn = Gtk.Button.new_from_icon_name('go-up-symbolic')
                up_btn.add_css_class('flat')
                up_btn.add_css_class('chalkboard-table-icon-btn')
                up_btn.set_sensitive(idx > 0)
                up_btn.set_tooltip_text('Move field up')
                up_btn.update_property([Gtk.AccessibleProperty.LABEL], [f'Move field {idx + 1} up'])
                up_btn.connect('clicked', lambda _b, i=idx: self._on_col_moved(i, -1))

                down_btn = Gtk.Button.new_from_icon_name('go-down-symbolic')
                down_btn.add_css_class('flat')
                down_btn.add_css_class('chalkboard-table-icon-btn')
                down_btn.set_sensitive(idx < total - 1)
                down_btn.set_tooltip_text('Move field down')
                down_btn.update_property([Gtk.AccessibleProperty.LABEL], [f'Move field {idx + 1} down'])
                down_btn.connect('clicked', lambda _b, i=idx: self._on_col_moved(i, 1))

                del_btn = Gtk.Button.new_from_icon_name('user-trash-symbolic')
                del_btn.add_css_class('flat')
                del_btn.add_css_class('chalkboard-table-icon-btn')
                del_btn.set_sensitive(total > 1)
                del_btn.set_tooltip_text('Delete field')
                del_btn.update_property([Gtk.AccessibleProperty.LABEL], [f'Delete field {idx + 1}'])
                del_btn.connect('clicked', lambda _b, i=idx: self._on_col_deleted(i))

                top.append(name_entry)
                top.append(up_btn)
                top.append(down_btn)
                top.append(del_btn)

                # Bottom line: editable type + quick SQL picker + constraint badge dropdown
                bot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
                type_entry = Gtk.Entry()
                type_entry.set_hexpand(True)
                type_entry.set_width_chars(8)
                type_entry.set_placeholder_text('TYPE')
                type_entry.set_text(str(col.get('type', '')))
                type_entry.add_css_class('chalkboard-schema-type-entry')
                type_entry.update_property([Gtk.AccessibleProperty.LABEL], [f'Field {idx + 1} type'])
                type_entry.connect('changed', lambda e, i=idx: self._on_col_edited(i, 'type', e.get_text()))
                type_entry.connect('activate', lambda _e, i=idx: self._on_advance(i))
                focus_t = Gtk.EventControllerFocus.new()
                focus_t.connect('enter', lambda _c, i=idx: self._set_active_row(i))
                type_entry.add_controller(focus_t)

                picker_btn = self._make_type_picker(type_entry)

                key_dd = Gtk.DropDown.new_from_strings(list(_KEY_LABELS))
                key_dd.add_css_class('chalkboard-schema-key')
                cur_key = str(col.get('key', '')).upper()
                sel_idx = TABLE_KEY_OPTIONS.index(cur_key) if cur_key in TABLE_KEY_OPTIONS else 0
                key_dd.set_selected(sel_idx)
                self._style_key_dropdown(key_dd, cur_key)
                key_dd.update_property([Gtk.AccessibleProperty.LABEL], [f'Field {idx + 1} constraint'])

                def _on_key_changed(dd, _pspec, i=idx):
                    k = TABLE_KEY_OPTIONS[dd.get_selected()] if dd.get_selected() < len(TABLE_KEY_OPTIONS) else ''
                    self._style_key_dropdown(dd, k)
                    self._on_col_edited(i, 'key', k)

                key_dd.connect('notify::selected', _on_key_changed)

                bot.append(type_entry)
                bot.append(picker_btn)
                bot.append(key_dd)

                card.append(top)
                card.append(bot)
                self._rows_box.append(card)
                self._row_cards.append(card)
                self._row_name_entries.append(name_entry)
        finally:
            self._syncing = False
