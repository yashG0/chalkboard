# window.py
#
# Copyright 2026 Yash Gaurkar
#
# SPDX-License-Identifier: GPL-3.0-or-later

import logging
from pathlib import Path
import threading
import time

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from .canvas.text_overlay import TextEditorOverlay
from .canvas.widget import ChalkboardCanvas
from .core.camera import Camera
from .core.document import Document
from .core.geometry import arrow_midpoint
from .core.interaction import (
    editor_screen_rect,
    shape_text_font_size,
    shape_text_inner_rect,
)
from .core.shape import ShapeType, new_shape
from .core.style import effective_text_align, resolve_swatch_color
from .hud.export_dialog import show_export_dialog
from .hud.inspector import PropertiesInspector
from .hud.status_pill import StatusPill
from .hud.table_editor import TableSchemaPanel
from .hud.toolbar import FloatingToolbar
from .hud.zoom_bar import ZoomBar
from .io.container import (
    CHALK_EXTENSION,
    clear_chalk_recovery,
    load_board,
    load_chalk_recovery,
    save_chalk,
    save_chalk_recovery,
)
from .io.json import (
    FILE_EXTENSION,
    DocumentError,
    clear_recovery,
    load_recovery,
    save_document,
    save_recovery,
)
from .io.png import export_png_bytes
from .io.svg import export_svg_string
from .platform import format_shortcut, primary_accel

_log = logging.getLogger(__name__)
AUTOSAVE_INTERVAL_SECONDS = 30
AUTOSAVE_MAX_DEFER_SECONDS = 60
AUTOSAVE_RETRY_SECONDS = 2
FOCUS_EXIT_HOLD_SECONDS = 2.0


@Gtk.Template(resource_path='/me/yashgaurkar/Chalkboard/window.ui')
class ChalkboardWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'ChalkboardWindow'

    toolbar_view = Gtk.Template.Child()
    toast_overlay = Gtk.Template.Child()
    canvas_overlay = Gtk.Template.Child()
    undo_button = Gtk.Template.Child()
    redo_button = Gtk.Template.Child()
    inspector_button = Gtk.Template.Child()
    focus_mode_button = Gtk.Template.Child()
    tool_lock_button = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.canvas = ChalkboardCanvas()
        self.canvas_overlay.set_child(self.canvas)
        self._text_editor = TextEditorOverlay(self.canvas_overlay)

        self._toolbar = FloatingToolbar(self.canvas)
        self.canvas_overlay.add_overlay(self._toolbar)

        self._zoom_bar = ZoomBar(self.canvas)
        self.canvas_overlay.add_overlay(self._zoom_bar)

        self._status_pill = StatusPill(self.canvas)
        self.canvas_overlay.add_overlay(self._status_pill)

        self._inspector_user_hidden = True
        self._inspector_user_shown = False
        self._syncing_inspector_btn = False
        self._inspector = PropertiesInspector(self.canvas)
        self._inspector.get_live_text = lambda: (
            self._text_editor.get_current_text() if self._text_editor.is_open else None
        )
        self.canvas_overlay.add_overlay(self._inspector)
        self._table_panel = TableSchemaPanel(
            self.canvas,
            on_changed=self._on_context_changed,
        )
        self.canvas_overlay.add_overlay(self._table_panel)
        self.inspector_button.connect('toggled', self._on_inspector_button_toggled)

        self._current_path: Path | None = None
        self._dirty = False
        self._allow_close = False
        self._discard_dialog_open = False
        self._centered = False
        self._suppress_initial_center = False

        self._focus_mode = False
        self._compact_layout = False
        self._focus_exit_hide_id = 0
        self._focus_exit_hold_until = 0.0
        self._focus_pointer_in_top = False
        self.toast_overlay.add_css_class('chalkboard-toolbar-visible')
        self._focus_exit_revealer = self._build_focus_exit_overlay()
        self.canvas_overlay.add_overlay(self._focus_exit_revealer)

        focus_motion = Gtk.EventControllerMotion.new()
        focus_motion.connect('enter', self._on_overlay_pointer_motion)
        focus_motion.connect('motion', self._on_overlay_pointer_motion)
        focus_motion.connect('leave', self._on_overlay_pointer_leave)
        self.canvas_overlay.add_controller(focus_motion)

        self._setup_actions()

        self.canvas.connect('camera-changed', self._on_camera_changed)
        self.canvas.connect('tool-changed', lambda *_: self._on_context_changed())
        self.canvas.connect('selection-changed', lambda *_: self._on_context_changed())
        self.canvas.connect('tool-lock-changed', self._on_canvas_tool_lock_changed)
        self.canvas.connect('history-changed', self._on_history_changed)
        self.canvas.connect('text-edit-requested', self._on_text_edit_requested)
        self.canvas.connect('table-edit-requested', self._on_table_edit_requested)
        self.canvas.connect('text-options-changed', lambda *_: self._on_text_options_changed())
        self.canvas.connect('canvas-blank-clicked', self._on_canvas_blank_clicked)
        self.canvas.connect('escape-pressed', lambda *_: self._on_escape_pressed())
        insp_key = Gtk.EventControllerKey.new()
        insp_key.connect('key-pressed', self._on_inspector_key_pressed)
        self._inspector.add_controller(insp_key)
        self._editing_target: tuple[str, float, float] | None = None
        self.canvas.connect('file-open-requested', lambda _c, p: self._confirm_discard(lambda: self.open_path(p)))
        self.tool_lock_button.connect(
            'toggled',
            lambda btn: self.canvas.set_tool_locked(btn.get_active()),
        )
        self.undo_button.connect('clicked', lambda *_: self.canvas.undo())
        self.redo_button.connect('clicked', lambda *_: self.canvas.redo())
        self.connect('map', self._on_first_map)
        self.connect('close-request', self._on_close_request)
        self.connect('notify::default-width', lambda *_: GLib.idle_add(self._reclamp_inspector))
        self.connect('notify::default-height', lambda *_: GLib.idle_add(self._reclamp_inspector))
        self.connect('notify::maximized', lambda *_: GLib.idle_add(self._reclamp_inspector))

        self._recovery_lock = threading.Lock()
        self._recovery_gen = 0
        self._autosave_first_deferred: float | None = None
        self._autosave_retry_id = 0
        self._autosave_id = GLib.timeout_add_seconds(AUTOSAVE_INTERVAL_SECONDS, self._on_autosave)
        self._setup_responsive_layout()
        self._update_inspector_visibility()
        self._update_title()

    def _setup_responsive_layout(self) -> None:
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse('max-width: 900px'))
        bp.connect('apply', lambda *_: self._set_compact_layout(True))
        bp.connect('unapply', lambda *_: self._set_compact_layout(False))
        self.add_breakpoint(bp)

    def _build_focus_exit_overlay(self) -> Gtk.Revealer:
        revealer = Gtk.Revealer()
        revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        revealer.set_transition_duration(150)
        revealer.set_halign(Gtk.Align.CENTER)
        revealer.set_valign(Gtk.Align.START)
        revealer.set_margin_top(8)
        revealer.set_reveal_child(False)
        revealer.set_visible(False)

        btn = Gtk.Button()
        btn.add_css_class('chalkboard-dock')
        btn.add_css_class('chalkboard-focus-exit')
        btn.set_focus_on_click(False)
        btn.set_icon_name('view-restore-symbolic')
        tip = f"Exit Focus Mode ({format_shortcut('F', shift=True)} / Esc)"
        btn.set_tooltip_text(tip)
        btn.update_property([Gtk.AccessibleProperty.LABEL], ['Exit Focus Mode'])
        btn.connect('clicked', lambda *_: self.set_focus_mode(False))
        revealer.set_child(btn)
        return revealer

    def _cancel_focus_exit_hide(self) -> None:
        if self._focus_exit_hide_id:
            GLib.source_remove(self._focus_exit_hide_id)
            self._focus_exit_hide_id = 0

    def _schedule_focus_exit_hide(self) -> None:
        self._cancel_focus_exit_hide()
        remaining = self._focus_exit_hold_until - time.monotonic()
        delay_ms = max(50, int(remaining * 1000))
        self._focus_exit_hide_id = GLib.timeout_add(delay_ms, self._on_focus_exit_hide_timeout)

    def _on_focus_exit_hide_timeout(self) -> bool:
        self._focus_exit_hide_id = 0
        if not self._focus_mode:
            return False
        if not self._focus_pointer_in_top:
            self._focus_exit_revealer.set_reveal_child(False)
        return False

    def _reveal_focus_exit(self, hold_seconds: float = FOCUS_EXIT_HOLD_SECONDS) -> None:
        self._focus_exit_revealer.set_visible(True)
        self._focus_exit_revealer.set_reveal_child(True)
        target = time.monotonic() + hold_seconds
        if target > self._focus_exit_hold_until:
            self._focus_exit_hold_until = target
        self._schedule_focus_exit_hide()

    def _on_overlay_pointer_motion(self, _ctrl, _x: float, y: float) -> None:
        if not self._focus_mode:
            return
        if y <= 10.0:
            self._focus_pointer_in_top = True
            if self.canvas._interaction is not None:
                return
            self._reveal_focus_exit()
        elif y > 56.0:
            self._focus_pointer_in_top = False
            if time.monotonic() >= self._focus_exit_hold_until:
                self._cancel_focus_exit_hide()
                self._focus_exit_revealer.set_reveal_child(False)
            elif not self._focus_exit_hide_id:
                self._schedule_focus_exit_hide()

    def _on_overlay_pointer_leave(self, _ctrl) -> None:
        if not self._focus_mode:
            return
        self._focus_pointer_in_top = False
        if time.monotonic() >= self._focus_exit_hold_until:
            self._cancel_focus_exit_hide()
            self._focus_exit_revealer.set_reveal_child(False)
        elif not self._focus_exit_hide_id:
            self._schedule_focus_exit_hide()

    def set_focus_mode(self, enabled: bool) -> None:
        """Toggle distraction-free Focus Mode using native AdwToolbarView chrome hiding."""
        enabled = bool(enabled)
        if self._focus_mode == enabled:
            return
        self._focus_mode = enabled

        action = self.lookup_action('focus-mode')
        if action is not None:
            state = action.get_state()
            if state is None or state.get_boolean() != enabled:
                action.set_state(GLib.Variant.new_boolean(enabled))

        self.toolbar_view.set_reveal_top_bars(not enabled)
        self.toolbar_view.set_extend_content_to_top_edge(enabled)

        self._toolbar.set_visible(not enabled)
        self._zoom_bar.set_visible(not enabled)
        self._status_pill.set_visible((not enabled) and (not self._compact_layout))
        self._update_inspector_visibility()

        if enabled:
            self.toast_overlay.remove_css_class('chalkboard-toolbar-visible')
            self._focus_pointer_in_top = False
            self._reveal_focus_exit(FOCUS_EXIT_HOLD_SECONDS)
            self.show_toast(
                f"Focus Mode — press Esc or {format_shortcut('F', shift=True)} to exit"
            )
            self.canvas.grab_focus()
        else:
            self._cancel_focus_exit_hide()
            self._focus_exit_hold_until = 0.0
            self._focus_pointer_in_top = False
            self.toast_overlay.add_css_class('chalkboard-toolbar-visible')
            self._focus_exit_revealer.set_reveal_child(False)
            self._focus_exit_revealer.set_visible(False)

    def _on_escape_pressed(self) -> None:
        if self._inspector.get_visible():
            self._hide_inspector()
        elif self._focus_mode:
            self.set_focus_mode(False)

    def _set_compact_layout(self, compact: bool) -> None:
        self._compact_layout = compact
        self._zoom_bar.set_margin_bottom(72 if compact else 14)
        self._inspector.set_bottom_reserve(128 if compact else 74)
        self._table_panel.set_bottom_reserve(128 if compact else 74)
        self._status_pill.set_visible((not compact) and (not self._focus_mode))

    def _reclamp_inspector(self) -> bool:
        self._inspector.reclamp_to_viewport()
        return False

    def show_toast(self, message: str) -> None:
        """Display a brief non-blocking toast notification."""
        toast = Adw.Toast.new(message)
        toast.set_timeout(2)
        self.toast_overlay.add_toast(toast)

    def _setup_actions(self) -> None:
        self._add_action('new', lambda *_: self._confirm_discard(self._new_document))
        self._add_action('open', lambda *_: self._confirm_discard(self._prompt_open))
        self._add_action('save', lambda *_: self.save_current())
        self._add_action('save-as', lambda *_: self._prompt_save_as())
        self._add_action('export', lambda *_: self._open_export_dialog())
        self._add_action('copy-png', lambda *_: self._copy_as_png(selection_only=False))
        self._add_action('copy-selection-png', lambda *_: self._copy_as_png(selection_only=True))
        self._add_action('copy-selection-svg', lambda *_: self._copy_selection_svg())

        focus_action = Gio.SimpleAction.new_stateful(
            'focus-mode',
            None,
            GLib.Variant.new_boolean(False),
        )
        focus_action.connect(
            'change-state',
            lambda act, val: self.set_focus_mode(val.get_boolean()),
        )
        self.add_action(focus_action)

        fs_action = Gio.SimpleAction.new_stateful(
            'fullscreen',
            None,
            GLib.Variant.new_boolean(False),
        )
        def _on_fullscreen(act, val):
            want = val.get_boolean()
            act.set_state(GLib.Variant.new_boolean(want))
            if want:
                self.fullscreen()
            else:
                self.unfullscreen()
        fs_action.connect('change-state', _on_fullscreen)
        self.add_action(fs_action)
        self.connect(
            'notify::fullscreened',
            lambda *_: fs_action.set_state(GLib.Variant.new_boolean(self.is_fullscreen())),
        )

        app = self.get_application()
        if app is not None:
            app.set_accels_for_action('win.new', [primary_accel('n')])
            app.set_accels_for_action('win.open', [primary_accel('o')])
            app.set_accels_for_action('win.save', [primary_accel('s')])
            app.set_accels_for_action('win.save-as', [primary_accel('s', shift=True)])
            app.set_accels_for_action('win.export', [primary_accel('e')])
            app.set_accels_for_action('win.focus-mode', [primary_accel('f', shift=True)])
            app.set_accels_for_action('win.fullscreen', ['F11'])
        self.undo_button.set_tooltip_text(f"Undo ({format_shortcut('Z')})")
        self.redo_button.set_tooltip_text(f"Redo ({format_shortcut('Z', shift=True)})")
        self.focus_mode_button.set_tooltip_text(f"Focus Mode ({format_shortcut('F', shift=True)})")

    def _add_action(self, name: str, callback) -> None:
        action = Gio.SimpleAction.new(name, None)
        action.connect('activate', callback)
        self.add_action(action)

    def _update_title(self) -> None:
        name = self.canvas.document.name
        prefix = '• ' if self._dirty else ''
        self.set_title(f'{prefix}{name} — Chalkboard')

    def _set_dirty(self, dirty: bool) -> None:
        if self._dirty != dirty:
            self._dirty = dirty
            self._update_title()

    def _on_first_map(self, _widget) -> None:
        if not self._centered:
            GLib.idle_add(self._center_when_allocated)
            self._check_recovery()

    def _center_when_allocated(self) -> bool:
        if self._centered or self._suppress_initial_center:
            self._centered = True
            return False
        width = self.canvas.get_width()
        height = self.canvas.get_height()
        if width <= 0 or height <= 0:
            return True
        self._centered = True
        self.canvas.camera.center_on(0.0, 0.0, width, height)
        self.canvas.queue_draw()
        return False

    def _clear_all_recovery(self) -> None:
        self._autosave_first_deferred = None
        self._cancel_autosave_retry()
        with self._recovery_lock:
            self._recovery_gen += 1
            clear_chalk_recovery()
            clear_recovery()

    def _flush_text_editor(self) -> None:
        if self._text_editor.is_open:
            self._text_editor.close(commit=True)

    def _check_recovery(self) -> None:
        chalk_rec = load_chalk_recovery()
        assets: dict[str, bytes] = {}
        if chalk_rec is not None:
            doc, cam, assets = chalk_rec
        else:
            recovered = load_recovery()
            if recovered is None:
                return
            doc, cam = recovered
        dialog = Adw.AlertDialog.new(
            'Recover Unsaved Board?',
            f'An autosaved copy of “{doc.name}” was found.',
        )
        dialog.add_response('discard', 'Discard')
        dialog.add_response('recover', 'Recover')
        dialog.set_response_appearance('recover', Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response('recover')

        def _on_response(_dlg, response: str) -> None:
            if response == 'recover':
                self._apply_loaded_document(doc, cam, path=None, dirty=True, assets=assets)
                self.show_toast('Recovered unsaved board')
            else:
                self._clear_all_recovery()

        dialog.connect('response', _on_response)
        dialog.present(self)

    def _cancel_autosave_retry(self) -> None:
        if self._autosave_retry_id:
            GLib.source_remove(self._autosave_retry_id)
            self._autosave_retry_id = 0

    def _on_autosave_retry(self) -> bool:
        self._autosave_retry_id = 0
        self._on_autosave()
        return False

    def _is_autosave_busy(self) -> bool:
        return self.canvas._interaction is not None or self._text_editor.is_open

    def _snapshot_for_autosave(self) -> Document:
        """Clone document state explicitly and fold in any live uncommitted text edit."""
        doc_snap = self.canvas.document.clone()
        if self._text_editor.is_open and self._editing_target is not None:
            shape_id, wx, wy = self._editing_target
            live_text = self._text_editor.get_current_text()
            if shape_id:
                snap_shape = doc_snap.get_shape(shape_id)
                if snap_shape is not None:
                    snap_shape.text = live_text
            elif live_text.strip():
                doc_snap.add_shape(
                    new_shape(
                        ShapeType.TEXT,
                        wx,
                        wy,
                        style=self.canvas.active_style,
                        text=live_text,
                        font_size=self.canvas.active_font_size,
                        font_family=self.canvas.active_font_family,
                        text_align=self.canvas.active_text_align,
                    )
                )
        return doc_snap

    def _on_autosave(self) -> bool:
        has_live_edit = False
        if self._text_editor.is_open and self._editing_target is not None:
            edit_id = self._editing_target[0]
            live_text = self._text_editor.get_current_text()
            if edit_id:
                target = self.canvas.document.get_shape(edit_id)
                has_live_edit = target is not None and live_text != target.text
            else:
                has_live_edit = bool(live_text.strip())

        if not self._dirty and not has_live_edit:
            self._autosave_first_deferred = None
            self._cancel_autosave_retry()
            return True

        now = time.monotonic()
        if self._is_autosave_busy():
            if self._autosave_first_deferred is None:
                self._autosave_first_deferred = now
            if (now - self._autosave_first_deferred) < AUTOSAVE_MAX_DEFER_SECONDS:
                if not self._autosave_retry_id:
                    self._autosave_retry_id = GLib.timeout_add_seconds(
                        AUTOSAVE_RETRY_SECONDS, self._on_autosave_retry
                    )
                return True

        self._autosave_first_deferred = None
        self._cancel_autosave_retry()

        # Snapshot immutable data on the GTK main thread; write & fsync off-thread
        doc_snap = self._snapshot_for_autosave()
        cam = self.canvas.camera
        cam_snap = Camera(
            x=cam.x,
            y=cam.y,
            zoom=cam.zoom,
            min_zoom=cam.min_zoom,
            max_zoom=cam.max_zoom,
        )
        assets_snap = dict(self.canvas.assets)
        with self._recovery_lock:
            gen = self._recovery_gen

        def _worker() -> None:
            with self._recovery_lock:
                if gen != self._recovery_gen:
                    return
                try:
                    if assets_snap:
                        save_chalk_recovery(doc_snap, cam_snap, assets_snap)
                        clear_recovery()
                    else:
                        save_recovery(doc_snap, cam_snap)
                        clear_chalk_recovery()
                except (OSError, DocumentError) as exc:
                    _log.warning('Autosave failed: %s', exc)

        threading.Thread(target=_worker, name='chalkboard-autosave', daemon=True).start()
        return True

    def _on_canvas_tool_lock_changed(self, _canvas, locked: bool) -> None:
        if self.tool_lock_button.get_active() != locked:
            self.tool_lock_button.set_active(locked)
        self.tool_lock_button.set_icon_name(
            'changes-prevent-symbolic' if locked else 'changes-allow-symbolic'
        )

    def _on_canvas_blank_clicked(self, *_args) -> None:
        self._hide_inspector()
        self._table_panel.set_visible(False)

    def _hide_inspector(self) -> None:
        if not self._inspector.get_visible() and self._inspector_user_hidden:
            return
        self._inspector_user_hidden = True
        self._inspector_user_shown = False
        self._update_inspector_visibility()

    def _on_inspector_key_pressed(self, _ctrl, keyval: int, _keycode: int, _state) -> bool:
        if keyval == Gdk.KEY_Escape and not self._text_editor.is_open:
            self._hide_inspector()
            self.canvas.grab_focus()
            return True
        return False

    def _on_inspector_button_toggled(self, btn: Gtk.ToggleButton) -> None:
        if self._syncing_inspector_btn:
            return
        if btn.get_active():
            self._inspector_user_hidden = False
            self._inspector_user_shown = True
        else:
            self._inspector_user_hidden = True
            self._inspector_user_shown = False
        self._on_context_changed()

    def _update_inspector_visibility(self) -> None:
        natural_has_content = self._inspector.has_content
        show = natural_has_content and not self._inspector_user_hidden and not self._focus_mode
        self._inspector.set_visible(show)
        show_schema = self._table_panel.has_target and not self._focus_mode
        self._table_panel.set_visible(show_schema)
        if self.inspector_button.get_active() != show:
            self._syncing_inspector_btn = True
            try:
                self.inspector_button.set_active(show)
            finally:
                self._syncing_inspector_btn = False

    def _on_context_changed(self) -> None:
        self._inspector.sync_from_selection(force_open=self._inspector_user_shown)
        self._table_panel.sync_from_selection()
        self._update_inspector_visibility()

    def _editor_text_style(self, shape_id: str, dark: bool) -> tuple[str | None, bool]:
        """Return ``(text_color_hex, bold)`` matching how Cairo draws ``shape_id``."""
        if not shape_id:
            return None, False
        shape = self.canvas.document.get_shape(shape_id)
        if shape is None:
            return None, False
        if shape.type == ShapeType.NOTE:
            # Sticky notes always render dark ink over their bright yellow body.
            return '#242426', False
        if shape.type == ShapeType.TABLE:
            # Table headers always render bold in primary card text color.
            return ('#f0f0f5' if dark else '#1f1f24'), True
        if shape.type == ShapeType.FRAME:
            return None, False
        return resolve_swatch_color(shape.style.stroke, dark=dark), False

    def _on_history_changed(self, _canvas) -> None:
        self.undo_button.set_sensitive(self.canvas.history.can_undo)
        self.redo_button.set_sensitive(self.canvas.history.can_redo)
        self._set_dirty(True)
        self._on_context_changed()

    def _compute_editor_geometry(
        self,
        shape_id: str,
        wx: float,
        wy: float,
    ) -> tuple[float, float, float, float, float, str, str, bool]:
        if shape_id:
            shape = self.canvas.document.get_shape(shape_id)
            if shape is not None:
                font_size = shape_text_font_size(shape)
                font_family = shape.font_family
                align = effective_text_align(shape.type.value, shape.text_align)
                if shape.type in (
                    ShapeType.RECTANGLE,
                    ShapeType.ELLIPSE,
                    ShapeType.DIAMOND,
                    ShapeType.CYLINDER,
                    ShapeType.NOTE,
                ):
                    inner = shape_text_inner_rect(shape)
                    sx, sy, sw, sh, font_px = editor_screen_rect(
                        inner,
                        self.canvas.camera,
                        font_size,
                    )
                    return sx, sy, sw, sh, font_px, font_family, align, True
                if shape.type == ShapeType.FRAME:
                    x1, y1, x2, _y2 = shape.normalized_bounds()
                    font_pt = 11.0
                    sx, sy = self.canvas.camera.world_to_screen(x1, y1 - 30.0)
                    font_px = max(8.0, font_pt * self.canvas.camera.zoom)
                    box_w = max(140.0, (x2 - x1) * self.canvas.camera.zoom)
                    box_h = max(28.0, font_px * (96.0 / 72.0) * 1.8)
                    return sx, sy, box_w, box_h, font_px, 'sans', 'left', False
                if shape.type == ShapeType.TABLE:
                    from .core.shape import TABLE_HEADER_H

                    x1, y1, x2, _y2 = shape.normalized_bounds()
                    sx, sy = self.canvas.camera.world_to_screen(x1 + 12.0, y1)
                    font_px = max(8.0, 13.0 * self.canvas.camera.zoom)
                    box_w = max(100.0, (x2 - x1 - 24.0) * self.canvas.camera.zoom)
                    box_h = max(28.0, TABLE_HEADER_H * self.canvas.camera.zoom)
                    return sx, sy, box_w, box_h, font_px, font_family, 'left', True
                if shape.type in (ShapeType.LINE, ShapeType.ARROW):
                    mx, my = arrow_midpoint(
                        shape.x,
                        shape.y,
                        shape.x + shape.width,
                        shape.y + shape.height,
                        shape.curve_offset,
                    )
                    sx, sy = self.canvas.camera.world_to_screen(mx, my)
                    font_px = max(8.0, font_size * self.canvas.camera.zoom)
                    box_w = max(160.0, 220.0 * self.canvas.camera.zoom)
                    box_h = max(36.0, font_px * (96.0 / 72.0) * 2.4)
                    return sx - box_w / 2.0, sy - box_h / 2.0, box_w, box_h, font_px, font_family, 'center', True
                # Standalone ShapeType.TEXT: keep natural width with breathing room (or wrapped width)
                sx, sy = self.canvas.camera.world_to_screen(shape.x, shape.y)
                font_px = max(8.0, font_size * self.canvas.camera.zoom)
                live = self.canvas._live_edit_text
                text_val = live if live is not None else shape.text
                from .canvas.renderer import measure_text_shape_size

                if self.canvas._editing_text_wrapped and shape.width > 0.0:
                    tw, th = measure_text_shape_size(
                        text_val or ' ',
                        font_size,
                        font_family,
                        max_width=shape.width,
                    )
                    box_w = max(48.0, (tw + 8.0) * self.canvas.camera.zoom)
                else:
                    nat_w, th = measure_text_shape_size(text_val or ' ', font_size, font_family)
                    avail_w = max(120.0, float(self.canvas.get_width()) - sx - 16.0)
                    box_w = min(avail_w, max(64.0, (nat_w + 18.0) * self.canvas.camera.zoom))
                box_h = max(32.0, (th + 8.0) * self.canvas.camera.zoom)
                return sx, sy, box_w, box_h, font_px, font_family, align, False
        sx, sy = self.canvas.camera.world_to_screen(wx, wy)
        font_px = max(8.0, self.canvas.active_font_size * self.canvas.camera.zoom)
        font_family = self.canvas.active_font_family
        align = self.canvas.active_text_align or 'left'
        live = self.canvas._live_edit_text or ''
        from .canvas.renderer import measure_text_shape_size

        nat_w, nat_h = measure_text_shape_size(
            live or ' ',
            self.canvas.active_font_size,
            font_family,
        )
        avail_w = max(120.0, float(self.canvas.get_width()) - sx - 16.0)
        box_w = min(avail_w, max(64.0, (nat_w + 22.0) * self.canvas.camera.zoom))
        box_h = max(32.0, (nat_h + 8.0) * self.canvas.camera.zoom)
        return sx, sy, box_w, box_h, font_px, font_family, align, False

    def _on_text_options_changed(self) -> None:
        if self._text_editor.is_open and self._editing_target is not None:
            sid, wx, wy = self._editing_target
            sx, sy, sw, sh, font_px, font_family, align, _centered = self._compute_editor_geometry(sid, wx, wy)
            dark = Adw.StyleManager.get_default().get_dark()
            text_color, bold = self._editor_text_style(sid, dark)
            self._text_editor.reposition(
                sx,
                sy,
                sw,
                sh,
                font_px=font_px,
                font_family=font_family,
                align=align,
                dark=dark,
                text_color=text_color,
                bold=bold,
            )
        self._on_context_changed()

    def _on_camera_changed(self, _canvas) -> None:
        if self._text_editor.is_open and self._editing_target is not None:
            sid, wx, wy = self._editing_target
            sx, sy, sw, sh, font_px, font_family, align, _centered = self._compute_editor_geometry(sid, wx, wy)
            dark = Adw.StyleManager.get_default().get_dark()
            text_color, bold = self._editor_text_style(sid, dark)
            self._text_editor.reposition(
                sx,
                sy,
                sw,
                sh,
                font_px=font_px,
                font_family=font_family,
                align=align,
                dark=dark,
                text_color=text_color,
                bold=bold,
            )

    def _on_text_edit_requested(self, _canvas, shape_id: str, wx: float, wy: float) -> None:
        if self._text_editor.is_open:
            self._text_editor.close(commit=True)

        initial = ''
        if shape_id:
            shape = self.canvas.document.get_shape(shape_id)
            if shape is not None:
                initial = shape.table_title if shape.type == ShapeType.TABLE else shape.text

        self._editing_target = (shape_id, wx, wy)
        self.canvas.begin_text_edit(shape_id)
        sx, sy, sw, sh, font_px, font_family, align, centered = self._compute_editor_geometry(shape_id, wx, wy)
        dark = Adw.StyleManager.get_default().get_dark()
        text_color, bold = self._editor_text_style(shape_id, dark)

        def _on_change(text: str) -> None:
            if self.canvas.preview_shape_text(shape_id, text):
                nsx, nsy, nsw, nsh, nfont_px, nfam, nalign, _c = self._compute_editor_geometry(shape_id, wx, wy)
                tc, is_bold = self._editor_text_style(shape_id, dark)
                self._text_editor.reposition(
                    nsx,
                    nsy,
                    nsw,
                    nsh,
                    font_px=nfont_px,
                    font_family=nfam,
                    align=nalign,
                    dark=dark,
                    text_color=tc,
                    bold=is_bold,
                )

        def _commit(text: str) -> None:
            self._editing_target = None
            if self.canvas.commit_text(shape_id, wx, wy, text):
                self._set_dirty(True)
            self._on_context_changed()
            if self.get_focus() is None:
                self.canvas.grab_focus()

        self._text_editor.open(
            sx,
            sy,
            initial,
            _commit,
            width=sw,
            height=sh,
            font_px=font_px,
            font_family=font_family,
            align=align,
            centered=centered,
            dark=dark,
            text_color=text_color,
            bold=bold,
            on_change=_on_change,
        )
        self._on_context_changed()

    def _on_table_edit_requested(self, _canvas, _shape_id: str, row_index: int) -> None:
        if self._text_editor.is_open:
            self._text_editor.close(commit=True)
        self._table_panel.sync_from_selection()
        self._update_inspector_visibility()
        self._table_panel.focus_row(row_index, select_all=True)

    def _apply_loaded_document(
        self,
        document: Document,
        camera,
        *,
        path: Path | None,
        dirty: bool = False,
        assets: dict[str, bytes] | None = None,
    ) -> None:
        self._flush_text_editor()
        self._suppress_initial_center = True
        self._centered = True
        self.canvas.document = document
        self.canvas.camera = camera
        self.canvas.assets = dict(assets) if assets is not None else {}
        self.canvas.selected_ids.clear()
        self.canvas.history.clear()
        self.canvas.clear_render_cache()
        self._current_path = path
        self._dirty = dirty
        self._autosave_first_deferred = None
        self._cancel_autosave_retry()
        self.undo_button.set_sensitive(False)
        self.redo_button.set_sensitive(False)
        self.canvas.emit('camera-changed')
        self._on_context_changed()
        self._status_pill.refresh()
        self._update_title()
        self.canvas.queue_draw()

    def _register_recent(self, path: Path) -> None:
        try:
            Gtk.RecentManager.get_default().add_item(path.resolve().as_uri())
        except Exception as exc:
            _log.warning('Could not add %s to recent files: %s', path, exc)

    def request_open_path(self, path_str: str) -> None:
        """Open a board path, prompting to save unsaved changes first."""
        self._confirm_discard(lambda: self.open_path(path_str))

    def open_path(self, path_str: str) -> None:
        """Open a ``.chalk`` or legacy ``.json`` board file by path."""
        try:
            doc, cam, assets = load_board(path_str)
        except DocumentError as exc:
            self._show_error('Could Not Open Board', str(exc))
            return
        self._clear_all_recovery()
        path = Path(path_str)
        self._apply_loaded_document(doc, cam, path=path, dirty=False, assets=assets)
        self._register_recent(path)
        self.show_toast(f'Opened “{doc.name}”')

    def _new_document(self) -> None:
        self._flush_text_editor()
        self.canvas.document = Document()
        self.canvas.assets.clear()
        self.canvas.selected_ids.clear()
        self.canvas.history.clear()
        self.canvas.clear_render_cache()
        self._current_path = None
        self._dirty = False
        self._clear_all_recovery()
        self.undo_button.set_sensitive(False)
        self.redo_button.set_sensitive(False)
        self.canvas.reset_view()
        self._on_context_changed()
        self._status_pill.refresh()
        self._update_title()
        self.canvas.queue_draw()

    def _file_filter(self) -> Gio.ListStore:
        flt = Gtk.FileFilter()
        flt.set_name('Chalkboard Boards (*.chalk, *.json)')
        flt.add_pattern('*.chalk')
        flt.add_pattern('*.json')
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        return store

    def _prompt_open(self) -> None:
        dialog = Gtk.FileDialog.new()
        dialog.set_title('Open Board')
        dialog.set_filters(self._file_filter())

        def _on_done(dlg, result) -> None:
            try:
                gfile = dlg.open_finish(result)
            except GLib.Error:
                return
            path_str = gfile.get_path()
            if path_str:
                self.open_path(path_str)

        dialog.open(self, None, _on_done)

    def save_current(self, on_saved=None) -> None:
        self._flush_text_editor()
        if self._current_path is None:
            self._prompt_save_as(on_saved=on_saved)
            return
        self._write_to_path(self._current_path, on_saved=on_saved)

    def _prompt_save_as(self, on_saved=None) -> None:
        self._flush_text_editor()
        dialog = Gtk.FileDialog.new()
        dialog.set_title('Save Board As')
        dialog.set_filters(self._file_filter())
        default_name = f'{self.canvas.document.name}{CHALK_EXTENSION}'
        dialog.set_initial_name(default_name)

        def _on_done(dlg, result) -> None:
            try:
                gfile = dlg.save_finish(result)
            except GLib.Error:
                return
            path_str = gfile.get_path()
            if not path_str:
                return
            path = Path(path_str)
            if not (path.name.endswith(CHALK_EXTENSION) or path.name.endswith('.json')):
                path = path.with_name(path.name + CHALK_EXTENSION)
            self._write_to_path(path, on_saved=on_saved)

        dialog.save(self, None, _on_done)

    def _write_to_path(self, path: Path, on_saved=None) -> None:
        try:
            stem = path.name
            if stem.endswith(CHALK_EXTENSION):
                stem = stem[: -len(CHALK_EXTENSION)]
            elif stem.endswith(FILE_EXTENSION):
                stem = stem[: -len(FILE_EXTENSION)]
            elif stem.endswith('.json'):
                stem = stem[: -len('.json')]
            if stem:
                self.canvas.document.name = stem
            if path.suffix.lower() == CHALK_EXTENSION:
                save_chalk(path, self.canvas.document, self.canvas.camera, self.canvas.assets)
            else:
                save_document(path, self.canvas.document, self.canvas.camera)
        except (OSError, DocumentError) as exc:
            self._show_error('Could Not Save Board', str(exc))
            return
        self._current_path = path
        self._set_dirty(False)
        self._update_title()
        self._register_recent(path)
        self._clear_all_recovery()
        self.show_toast(f'Saved “{self.canvas.document.name}”')
        if on_saved is not None:
            on_saved()

    def _confirm_discard(self, proceed) -> None:
        self._flush_text_editor()
        if not self._dirty:
            proceed()
            return
        if self._discard_dialog_open:
            return
        self._discard_dialog_open = True
        dialog = Adw.AlertDialog.new(
            'Save Changes?',
            f'“{self.canvas.document.name}” has unsaved changes.',
        )
        dialog.add_response('cancel', 'Cancel')
        dialog.add_response('discard', 'Discard')
        dialog.add_response('save', 'Save')
        dialog.set_response_appearance('discard', Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_response_appearance('save', Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response('save')

        def _on_response(_dlg, response: str) -> None:
            self._discard_dialog_open = False
            if response == 'discard':
                self._clear_all_recovery()
                proceed()
            elif response == 'save':
                self.save_current(on_saved=proceed)

        dialog.connect('response', _on_response)
        dialog.present(self)

    def _show_error(self, heading: str, body: str) -> None:
        dialog = Adw.AlertDialog.new(heading, body)
        dialog.add_response('ok', 'OK')
        dialog.set_default_response('ok')
        dialog.present(self)

    def _open_export_dialog(self) -> None:
        self._flush_text_editor()
        dark = Adw.StyleManager.get_default().get_dark()
        show_export_dialog(
            self,
            self.canvas.document,
            dark=dark,
            assets=self.canvas.assets,
            corner_radius=self.canvas.corner_radius,
            on_error=self._show_error,
        )

    def _target_document(self, selection_only: bool) -> Document | None:
        if not selection_only:
            return self.canvas.document
        selected = [s for s in self.canvas.document.shapes if s.id in self.canvas.selected_ids]
        if not selected:
            self.show_toast('Select one or more shapes first')
            return None
        return Document(name=self.canvas.document.name, shapes=selected)

    def _copy_as_png(self, *, selection_only: bool = False) -> None:
        self._flush_text_editor()
        target_doc = self._target_document(selection_only)
        if target_doc is None:
            return
        try:
            dark = Adw.StyleManager.get_default().get_dark()
            png_data = export_png_bytes(
                target_doc,
                scale=2,
                transparent=selection_only,
                dark=dark,
                assets=self.canvas.assets,
                corner_radius=self.canvas.corner_radius,
            )
            display = self.get_display()
            if display is not None:
                provider = Gdk.ContentProvider.new_for_bytes('image/png', GLib.Bytes.new(png_data))
                display.get_clipboard().set_content(provider)
            label = 'selection PNG' if selection_only else 'PNG'
            self.show_toast(f'Copied {label} to clipboard')
        except Exception as exc:
            self._show_error('Could Not Copy PNG', str(exc))

    def _copy_selection_svg(self) -> None:
        self._flush_text_editor()
        target_doc = self._target_document(selection_only=True)
        if target_doc is None:
            return
        try:
            dark = Adw.StyleManager.get_default().get_dark()
            svg_text = export_svg_string(
                target_doc,
                transparent=True,
                dark=dark,
                assets=self.canvas.assets,
                corner_radius=self.canvas.corner_radius,
            )
            display = self.get_display()
            if display is not None:
                display.get_clipboard().set(svg_text)
            self.show_toast('Copied selection SVG to clipboard')
        except Exception as exc:
            self._show_error('Could Not Copy SVG', str(exc))

    def _on_close_request(self, _window) -> bool:
        self._flush_text_editor()
        if self._allow_close or not self._dirty:
            self._cancel_focus_exit_hide()
            self._cancel_autosave_retry()
            if self._autosave_id:
                GLib.source_remove(self._autosave_id)
                self._autosave_id = 0
            return False

        def _close() -> None:
            self._allow_close = True
            self.close()

        self._confirm_discard(_close)
        return True
