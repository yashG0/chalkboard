# SPDX-License-Identifier: GPL-3.0-or-later
"""Inline multi-line text editing overlay for canvas shapes and annotations."""

from gi.repository import Gdk, GLib, Gtk


class TextEditorOverlay:
    """Manages an inline ``Gtk.TextView`` positioned inside a ``Gtk.Overlay``."""

    def __init__(self, overlay: Gtk.Overlay):
        self._overlay = overlay
        self._container: Gtk.Box | None = None
        self._view: Gtk.TextView | None = None
        self._css_provider: Gtk.CssProvider | None = None
        self._on_commit = None
        self._on_change = None
        self._closing = False
        self._pending_close_id = 0

    @property
    def is_open(self) -> bool:
        return self._view is not None

    def open(
        self,
        screen_x: float,
        screen_y: float,
        initial_text: str,
        on_commit,
        *,
        width: float = 180.0,
        height: float = 36.0,
        font_px: float = 16.0,
        centered: bool = False,
        dark: bool = False,
        on_change=None,
    ) -> None:
        """Open the inline multi-line editor aligned to the given screen rect."""
        self.close(commit=True)
        self._on_commit = on_commit
        self._on_change = on_change

        view = Gtk.TextView()
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        view.set_accepts_tab(False)
        view.set_justification(Gtk.Justification.CENTER if centered else Gtk.Justification.LEFT)
        view.set_hexpand(True)
        view.set_vexpand(True)
        view.set_valign(Gtk.Align.CENTER if centered else Gtk.Align.START)
        view.set_top_margin(0 if centered else 4)
        view.set_bottom_margin(0 if centered else 4)
        view.set_left_margin(2 if centered else 4)
        view.set_right_margin(2 if centered else 4)
        view.add_css_class('chalkboard-inline-editor')

        container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        container.set_halign(Gtk.Align.START)
        container.set_valign(Gtk.Align.START)
        container.append(view)

        # Clicking anywhere inside the padded shape area keeps focus in the editor.
        box_click = Gtk.GestureClick.new()
        box_click.connect('pressed', lambda *_: view.grab_focus())
        container.add_controller(box_click)

        buf = view.get_buffer()
        buf.set_text(initial_text)
        buf.connect('changed', self._on_buffer_changed)

        self._css_provider = Gtk.CssProvider()
        self._apply_css(font_px=font_px, dark=dark)
        view.get_style_context().add_provider(
            self._css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        # Esc finishes and keeps the text; Enter inserts a newline naturally.
        key = Gtk.EventControllerKey.new()
        key.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key.connect('key-pressed', self._on_key_pressed)
        view.add_controller(key)

        focus = Gtk.EventControllerFocus.new()
        focus.connect('leave', lambda *_: self._schedule_close(view, commit=True))
        view.add_controller(focus)

        self._container = container
        self._view = view
        self.reposition(screen_x, screen_y, width, height, font_px=font_px, dark=dark)
        self._overlay.add_overlay(container)
        view.grab_focus()

        # Place cursor at end (or select all if non-empty label)
        if initial_text:
            start_it = buf.get_start_iter()
            end_it = buf.get_end_iter()
            buf.select_range(start_it, end_it)
        else:
            buf.place_cursor(buf.get_end_iter())

    def _apply_css(self, *, font_px: float, dark: bool) -> None:
        if self._css_provider is None:
            return
        fg = '#f0f0f2' if dark else '#222222'
        css = (
            f'textview.chalkboard-inline-editor, '
            f'textview.chalkboard-inline-editor text {{ '
            f'background-color: transparent; '
            f'color: {fg}; '
            f'caret-color: {fg}; '
            f'font-family: Sans; '
            f'font-size: {font_px:.2f}px; '
            f'}}'
        )
        self._css_provider.load_from_data(css.encode('utf-8'))

    def reposition(
        self,
        screen_x: float,
        screen_y: float,
        width: float,
        height: float,
        *,
        font_px: float | None = None,
        dark: bool = False,
    ) -> None:
        """Update overlay geometry and font size (e.g. after zoom/pan or growth)."""
        if self._container is None or self._view is None:
            return
        self._container.set_margin_start(int(round(screen_x)))
        self._container.set_margin_top(int(round(screen_y)))
        self._container.set_size_request(max(24, int(round(width))), max(24, int(round(height))))
        if font_px is not None:
            self._apply_css(font_px=font_px, dark=dark)

    def _get_text(self) -> str:
        if self._view is None:
            return ''
        buf = self._view.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)

    def _on_buffer_changed(self, _buf) -> None:
        if self._on_change is not None and not self._closing:
            self._on_change(self._get_text())

    def _cancel_pending_close(self) -> None:
        if self._pending_close_id:
            GLib.source_remove(self._pending_close_id)
            self._pending_close_id = 0

    def _schedule_close(self, view: Gtk.TextView, *, commit: bool) -> None:
        """Defer closing out of GTK's focus-leave signal to avoid re-entrant unparenting."""
        if self._closing or self._view is not view or self._pending_close_id:
            return

        def _do_close() -> bool:
            self._pending_close_id = 0
            if self._view is view:
                self.close(commit=commit)
            return False

        self._pending_close_id = GLib.idle_add(_do_close)

    def _on_key_pressed(self, _ctrl, keyval: int, _keycode: int, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            if self._view is not None:
                self._schedule_close(self._view, commit=True)
            return True
        return False

    def close(self, *, commit: bool) -> None:
        self._cancel_pending_close()
        if self._view is None or self._closing:
            return
        self._closing = True
        container = self._container
        callback = self._on_commit
        text = self._get_text()
        self._container = None
        self._view = None
        self._on_commit = None
        self._on_change = None
        self._css_provider = None

        if container is not None:
            self._overlay.remove_overlay(container)
        self._closing = False
        if callback is not None:
            callback(text if commit else '')
