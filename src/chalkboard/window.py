# window.py
#
# Copyright 2026 Yash Gaurkar
#
# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from .canvas.text_overlay import TextEditorOverlay
from .canvas.tools import Tool
from .canvas.widget import ChalkboardCanvas
from .core.document import Document
from .hud.export_dialog import show_export_dialog
from .hud.inspector import PropertiesInspector
from .hud.zoom_bar import ZoomBar
from .io.json import (
    FILE_EXTENSION,
    DocumentError,
    clear_recovery,
    load_document,
    load_recovery,
    save_document,
    save_recovery,
)
from .io.png import export_png_bytes

AUTOSAVE_INTERVAL_SECONDS = 30


@Gtk.Template(resource_path='/me/yashgaurkar/Chalkboard/window.ui')
class ChalkboardWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'ChalkboardWindow'

    toast_overlay = Gtk.Template.Child()
    canvas_overlay = Gtk.Template.Child()
    undo_button = Gtk.Template.Child()
    redo_button = Gtk.Template.Child()
    inspector_button = Gtk.Template.Child()
    tool_select = Gtk.Template.Child()
    tool_rect = Gtk.Template.Child()
    tool_ellipse = Gtk.Template.Child()
    tool_diamond = Gtk.Template.Child()
    tool_line = Gtk.Template.Child()
    tool_arrow = Gtk.Template.Child()
    tool_freehand = Gtk.Template.Child()
    tool_highlighter = Gtk.Template.Child()
    tool_text = Gtk.Template.Child()
    tool_frame = Gtk.Template.Child()
    tool_note = Gtk.Template.Child()
    tool_eraser = Gtk.Template.Child()
    tool_lock_button = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.canvas = ChalkboardCanvas()
        self.canvas_overlay.set_child(self.canvas)
        self._text_editor = TextEditorOverlay(self.canvas_overlay)

        self._zoom_bar = ZoomBar(self.canvas)
        self.canvas_overlay.add_overlay(self._zoom_bar)

        self._inspector = PropertiesInspector(self.canvas)
        self._inspector.set_visible(False)
        self.canvas_overlay.add_overlay(self._inspector)
        self.inspector_button.connect(
            'toggled',
            lambda btn: self._inspector.set_visible(btn.get_active()),
        )

        self._current_path: Path | None = None
        self._dirty = False
        self._allow_close = False
        self._centered = False

        self._tool_buttons = {
            Tool.SELECT: self.tool_select,
            Tool.RECTANGLE: self.tool_rect,
            Tool.ELLIPSE: self.tool_ellipse,
            Tool.DIAMOND: self.tool_diamond,
            Tool.LINE: self.tool_line,
            Tool.ARROW: self.tool_arrow,
            Tool.FREEHAND: self.tool_freehand,
            Tool.HIGHLIGHTER: self.tool_highlighter,
            Tool.TEXT: self.tool_text,
            Tool.FRAME: self.tool_frame,
            Tool.NOTE: self.tool_note,
            Tool.ERASER: self.tool_eraser,
        }
        for tool, button in self._tool_buttons.items():
            button.connect('toggled', self._on_tool_toggled, tool)

        self._setup_actions()

        self.canvas.connect('tool-changed', self._on_canvas_tool_changed)
        self.canvas.connect('tool-lock-changed', self._on_canvas_tool_lock_changed)
        self.canvas.connect('history-changed', self._on_history_changed)
        self.canvas.connect('text-edit-requested', self._on_text_edit_requested)
        self.tool_lock_button.connect(
            'toggled',
            lambda btn: self.canvas.set_tool_locked(btn.get_active()),
        )
        self.undo_button.connect('clicked', lambda *_: self.canvas.undo())
        self.redo_button.connect('clicked', lambda *_: self.canvas.redo())
        self.connect('map', self._on_first_map)
        self.connect('close-request', self._on_close_request)

        self._autosave_id = GLib.timeout_add_seconds(AUTOSAVE_INTERVAL_SECONDS, self._on_autosave)
        self._update_title()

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
        self._add_action('copy-png', lambda *_: self._copy_as_png())

        app = self.get_application()
        if app is not None:
            app.set_accels_for_action('win.new', ['<control>n'])
            app.set_accels_for_action('win.open', ['<control>o'])
            app.set_accels_for_action('win.save', ['<control>s'])
            app.set_accels_for_action('win.save-as', ['<control><shift>s'])
            app.set_accels_for_action('win.export', ['<control>e'])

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
            self._centered = True
            width = self.canvas.get_width() or self.get_default_size()[0]
            height = self.canvas.get_height() or self.get_default_size()[1]
            self.canvas.camera.center_on(0.0, 0.0, width, height)
            self.canvas.queue_draw()
            self._check_recovery()

    def _check_recovery(self) -> None:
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
                self._apply_loaded_document(doc, cam, path=None, dirty=True)
                self.show_toast('Recovered unsaved board')
            else:
                clear_recovery()

        dialog.connect('response', _on_response)
        dialog.present(self)

    def _on_autosave(self) -> bool:
        if self._dirty:
            try:
                save_recovery(self.canvas.document, self.canvas.camera)
            except OSError:
                pass
        return True

    def _on_tool_toggled(self, button: Gtk.ToggleButton, tool: Tool) -> None:
        if button.get_active():
            self.canvas.set_tool(tool)

    def _on_canvas_tool_changed(self, _canvas, tool_name: str) -> None:
        tool = Tool(tool_name)
        button = self._tool_buttons.get(tool)
        if button is not None and not button.get_active():
            button.set_active(True)

    def _on_canvas_tool_lock_changed(self, _canvas, locked: bool) -> None:
        if self.tool_lock_button.get_active() != locked:
            self.tool_lock_button.set_active(locked)
        self.tool_lock_button.set_icon_name(
            'changes-prevent-symbolic' if locked else 'changes-allow-symbolic'
        )

    def _on_history_changed(self, _canvas) -> None:
        self.undo_button.set_sensitive(self.canvas.history.can_undo)
        self.redo_button.set_sensitive(self.canvas.history.can_redo)
        self._set_dirty(True)
        self._inspector.sync_from_selection()

    def _on_text_edit_requested(self, _canvas, shape_id: str, wx: float, wy: float) -> None:
        sx, sy = self.canvas.camera.world_to_screen(wx, wy)
        initial = ''
        if shape_id:
            shape = self.canvas.document.get_shape(shape_id)
            if shape is not None:
                initial = shape.text

        def _commit(text: str) -> None:
            if self.canvas.commit_text(shape_id, wx, wy, text):
                self._set_dirty(True)
            self.canvas.grab_focus()

        self._text_editor.open(sx, sy, initial, _commit)

    def _apply_loaded_document(
        self,
        document: Document,
        camera,
        *,
        path: Path | None,
        dirty: bool = False,
    ) -> None:
        self.canvas.document = document
        self.canvas.camera = camera
        self.canvas.selected_ids.clear()
        self.canvas.history.clear()
        self.canvas.clear_render_cache()
        self._current_path = path
        self._dirty = dirty
        self.undo_button.set_sensitive(False)
        self.redo_button.set_sensitive(False)
        self.canvas.emit('camera-changed')
        self._inspector.sync_from_selection()
        self._update_title()
        self.canvas.queue_draw()

    def _new_document(self) -> None:
        self.canvas.document = Document()
        self.canvas.selected_ids.clear()
        self.canvas.history.clear()
        self.canvas.clear_render_cache()
        self._current_path = None
        self._dirty = False
        clear_recovery()
        self.undo_button.set_sensitive(False)
        self.redo_button.set_sensitive(False)
        self.canvas.reset_view()
        self._inspector.sync_from_selection()
        self._update_title()
        self.canvas.queue_draw()

    def _file_filter(self) -> Gio.ListStore:
        flt = Gtk.FileFilter()
        flt.set_name('Chalkboard Documents (*.chalkboard.json, *.json)')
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
            if not path_str:
                return
            try:
                doc, cam = load_document(path_str)
            except DocumentError as exc:
                self._show_error('Could Not Open Board', str(exc))
                return
            clear_recovery()
            self._apply_loaded_document(doc, cam, path=Path(path_str), dirty=False)
            self.show_toast(f'Opened “{doc.name}”')

        dialog.open(self, None, _on_done)

    def save_current(self, on_saved=None) -> None:
        if self._current_path is None:
            self._prompt_save_as(on_saved=on_saved)
            return
        self._write_to_path(self._current_path, on_saved=on_saved)

    def _prompt_save_as(self, on_saved=None) -> None:
        dialog = Gtk.FileDialog.new()
        dialog.set_title('Save Board As')
        dialog.set_filters(self._file_filter())
        default_name = f'{self.canvas.document.name}{FILE_EXTENSION}'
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
            if not path.name.endswith('.json'):
                path = path.with_name(path.name + FILE_EXTENSION)
            self._write_to_path(path, on_saved=on_saved)

        dialog.save(self, None, _on_done)

    def _write_to_path(self, path: Path, on_saved=None) -> None:
        try:
            stem = path.name
            if stem.endswith(FILE_EXTENSION):
                stem = stem[: -len(FILE_EXTENSION)]
            elif stem.endswith('.json'):
                stem = stem[: -len('.json')]
            if stem:
                self.canvas.document.name = stem
            save_document(path, self.canvas.document, self.canvas.camera)
        except OSError as exc:
            self._show_error('Could Not Save Board', str(exc))
            return
        self._current_path = path
        self._set_dirty(False)
        self._update_title()
        clear_recovery()
        self.show_toast(f'Saved “{self.canvas.document.name}”')
        if on_saved is not None:
            on_saved()

    def _confirm_discard(self, proceed) -> None:
        if not self._dirty:
            proceed()
            return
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
            if response == 'discard':
                clear_recovery()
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
        dark = Adw.StyleManager.get_default().get_dark()
        show_export_dialog(self, self.canvas.document, dark=dark, on_error=self._show_error)

    def _copy_as_png(self) -> None:
        try:
            dark = Adw.StyleManager.get_default().get_dark()
            png_data = export_png_bytes(self.canvas.document, scale=2, transparent=False, dark=dark)
            texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(png_data))
            display = self.get_display()
            if display is not None:
                display.get_clipboard().set_texture(texture)
            self.show_toast('Copied PNG to clipboard')
        except Exception as exc:
            self._show_error('Could Not Copy PNG', str(exc))

    def _on_close_request(self, _window) -> bool:
        if self._allow_close or not self._dirty:
            if self._autosave_id:
                GLib.source_remove(self._autosave_id)
                self._autosave_id = 0
            return False

        def _close() -> None:
            self._allow_close = True
            self.close()

        self._confirm_discard(_close)
        return True
