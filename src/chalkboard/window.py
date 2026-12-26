# window.py
#
# Copyright 2026 Yash Gaurkar
#
# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from .canvas.text_overlay import TextEditorOverlay
from .canvas.widget import ChalkboardCanvas
from .core.document import Document
from .core.interaction import (
    editor_screen_rect,
    shape_text_font_size,
    shape_text_inner_rect,
)
from .core.shape import ShapeType
from .hud.export_dialog import show_export_dialog
from .hud.inspector import PropertiesInspector
from .hud.toolbar import FloatingToolbar
from .hud.zoom_bar import ZoomBar
from .io.container import CHALK_EXTENSION, load_board, save_chalk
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

AUTOSAVE_INTERVAL_SECONDS = 30


@Gtk.Template(resource_path='/me/yashgaurkar/Chalkboard/window.ui')
class ChalkboardWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'ChalkboardWindow'

    toast_overlay = Gtk.Template.Child()
    canvas_overlay = Gtk.Template.Child()
    undo_button = Gtk.Template.Child()
    redo_button = Gtk.Template.Child()
    inspector_button = Gtk.Template.Child()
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

        self._setup_actions()

        self.canvas.connect('camera-changed', self._on_camera_changed)
        self.canvas.connect('tool-lock-changed', self._on_canvas_tool_lock_changed)
        self.canvas.connect('history-changed', self._on_history_changed)
        self.canvas.connect('text-edit-requested', self._on_text_edit_requested)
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
        self._add_action('copy-png', lambda *_: self._copy_as_png(selection_only=False))
        self._add_action('copy-selection-png', lambda *_: self._copy_as_png(selection_only=True))
        self._add_action('copy-selection-svg', lambda *_: self._copy_selection_svg())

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

    def _compute_editor_geometry(
        self,
        shape_id: str,
        wx: float,
        wy: float,
    ) -> tuple[float, float, float, float, float, bool]:
        if shape_id:
            shape = self.canvas.document.get_shape(shape_id)
            if shape is not None:
                font_size = shape_text_font_size(shape)
                if shape.type in (
                    ShapeType.RECTANGLE,
                    ShapeType.ELLIPSE,
                    ShapeType.DIAMOND,
                    ShapeType.NOTE,
                ):
                    inner = shape_text_inner_rect(shape)
                    sx, sy, sw, sh, font_px = editor_screen_rect(
                        inner,
                        self.canvas.camera,
                        font_size,
                    )
                    return sx, sy, sw, sh, font_px, True
                sx, sy = self.canvas.camera.world_to_screen(wx, wy)
                font_px = max(8.0, font_size * self.canvas.camera.zoom)
                return sx, sy, max(120.0, shape.width * self.canvas.camera.zoom), max(32.0, font_px * 1.8), font_px, False
        sx, sy = self.canvas.camera.world_to_screen(wx, wy)
        font_px = max(8.0, 18.0 * self.canvas.camera.zoom)
        return sx, sy, 180.0, max(32.0, font_px * 1.8), font_px, False

    def _on_camera_changed(self, _canvas) -> None:
        if self._text_editor.is_open and self._editing_target is not None:
            sid, wx, wy = self._editing_target
            sx, sy, sw, sh, font_px, _centered = self._compute_editor_geometry(sid, wx, wy)
            dark = Adw.StyleManager.get_default().get_dark()
            self._text_editor.reposition(sx, sy, sw, sh, font_px=font_px, dark=dark)

    def _on_text_edit_requested(self, _canvas, shape_id: str, wx: float, wy: float) -> None:
        if self._text_editor.is_open:
            self._text_editor.close(commit=True)

        initial = ''
        if shape_id:
            shape = self.canvas.document.get_shape(shape_id)
            if shape is not None:
                initial = shape.text

        self._editing_target = (shape_id, wx, wy)
        self.canvas.begin_text_edit(shape_id)
        sx, sy, sw, sh, font_px, centered = self._compute_editor_geometry(shape_id, wx, wy)
        dark = Adw.StyleManager.get_default().get_dark()

        def _on_change(text: str) -> None:
            if shape_id and self.canvas.preview_shape_text(shape_id, text):
                nsx, nsy, nsw, nsh, nfont_px, _ = self._compute_editor_geometry(shape_id, wx, wy)
                self._text_editor.reposition(nsx, nsy, nsw, nsh, font_px=nfont_px, dark=dark)

        def _commit(text: str) -> None:
            self._editing_target = None
            if self.canvas.commit_text(shape_id, wx, wy, text):
                self._set_dirty(True)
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
            centered=centered,
            dark=dark,
            on_change=_on_change,
        )

    def _apply_loaded_document(
        self,
        document: Document,
        camera,
        *,
        path: Path | None,
        dirty: bool = False,
        assets: dict[str, bytes] | None = None,
    ) -> None:
        self.canvas.document = document
        self.canvas.camera = camera
        self.canvas.assets = dict(assets) if assets is not None else {}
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

    def _register_recent(self, path: Path) -> None:
        try:
            Gtk.RecentManager.get_default().add_item(path.resolve().as_uri())
        except Exception:
            pass

    def open_path(self, path_str: str) -> None:
        """Open a ``.chalk`` or legacy ``.json`` board file by path."""
        try:
            doc, cam, assets = load_board(path_str)
        except DocumentError as exc:
            self._show_error('Could Not Open Board', str(exc))
            return
        clear_recovery()
        path = Path(path_str)
        self._apply_loaded_document(doc, cam, path=path, dirty=False, assets=assets)
        self._register_recent(path)
        self.show_toast(f'Opened “{doc.name}”')

    def _new_document(self) -> None:
        self.canvas.document = Document()
        self.canvas.assets.clear()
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
        if self._current_path is None:
            self._prompt_save_as(on_saved=on_saved)
            return
        self._write_to_path(self._current_path, on_saved=on_saved)

    def _prompt_save_as(self, on_saved=None) -> None:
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

    def _target_document(self, selection_only: bool) -> Document | None:
        if not selection_only:
            return self.canvas.document
        selected = [s for s in self.canvas.document.shapes if s.id in self.canvas.selected_ids]
        if not selected:
            self.show_toast('Select one or more shapes first')
            return None
        return Document(name=self.canvas.document.name, shapes=selected)

    def _copy_as_png(self, *, selection_only: bool = False) -> None:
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
            )
            texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(png_data))
            display = self.get_display()
            if display is not None:
                display.get_clipboard().set_texture(texture)
            label = 'selection PNG' if selection_only else 'PNG'
            self.show_toast(f'Copied {label} to clipboard')
        except Exception as exc:
            self._show_error('Could Not Copy PNG', str(exc))

    def _copy_selection_svg(self) -> None:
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
            )
            display = self.get_display()
            if display is not None:
                display.get_clipboard().set(svg_text)
            self.show_toast('Copied selection SVG to clipboard')
        except Exception as exc:
            self._show_error('Could Not Copy SVG', str(exc))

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
