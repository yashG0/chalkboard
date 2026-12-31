# SPDX-License-Identifier: GPL-3.0-or-later
"""Inline multi-line text editing overlay for canvas shapes and annotations."""

import math

from gi.repository import Gdk, GLib, Gtk

from ..core.style import (
    DEFAULT_DARK_STROKE_HEX,
    DEFAULT_FONT_FAMILY,
    DEFAULT_STROKE,
    FONT_FAMILY_TO_CSS,
    normalize_font_family,
)
from ..platform import is_macos
from .renderer import measure_wrapped_text_height


def _gtk_justification(align: str) -> Gtk.Justification:
    if align == 'center':
        return Gtk.Justification.CENTER
    if align == 'right':
        return Gtk.Justification.RIGHT
    return Gtk.Justification.LEFT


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
        self._font_px = 16.0
        self._font_family = DEFAULT_FONT_FAMILY
        self._align = 'left'
        self._centered = False
        self._text_color: str | None = None
        self._bold = False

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
        font_family: str = DEFAULT_FONT_FAMILY,
        align: str | None = None,
        centered: bool = False,
        dark: bool = False,
        text_color: str | None = None,
        bold: bool = False,
        on_change=None,
    ) -> None:
        """Open the inline multi-line editor aligned to the given screen rect."""
        self.close(commit=True)
        self._on_commit = on_commit
        self._on_change = on_change
        self._centered = bool(centered)
        eff_align = align if align in ('left', 'center', 'right') else ('center' if centered else 'left')
        eff_family = normalize_font_family(font_family)

        view = Gtk.TextView()
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        view.set_accepts_tab(False)
        view.set_justification(_gtk_justification(eff_align))
        view.set_hexpand(True)
        # Expand to the container slot so Gtk.Align.CENTER centers multi-line text reliably.
        view.set_vexpand(True)
        view.set_valign(Gtk.Align.CENTER if centered else Gtk.Align.START)
        # Symmetric vertical padding keeps Gtk.TextView text aligned identically to Cairo.
        view.set_top_margin(3)
        view.set_bottom_margin(3)
        view.set_left_margin(0)
        view.set_right_margin(0)
        view.set_cursor_visible(True)
        view.add_css_class('chalkboard-inline-editor')

        container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        container.set_halign(Gtk.Align.START)
        container.set_valign(Gtk.Align.START)
        container.set_overflow(Gtk.Overflow.VISIBLE)
        container.append(view)

        # Clicking anywhere inside the padded shape area keeps focus in the editor.
        box_click = Gtk.GestureClick.new()
        box_click.connect('pressed', lambda *_: view.grab_focus())
        container.add_controller(box_click)

        buf = view.get_buffer()
        buf.set_text(initial_text)
        buf.connect('changed', self._on_buffer_changed)

        self._css_provider = Gtk.CssProvider()
        self._font_family = eff_family
        self._align = eff_align
        self._text_color = text_color
        self._bold = bool(bold)
        self._apply_css(
            font_px=font_px,
            font_family=eff_family,
            dark=dark,
            text_color=text_color,
            bold=self._bold,
        )
        display = self._overlay.get_display()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display,
                self._css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

        # Esc or Ctrl/Cmd+Enter finishes and keeps text; plain Enter inserts a newline.
        key = Gtk.EventControllerKey.new()
        key.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key.connect('key-pressed', self._on_key_pressed)
        view.add_controller(key)

        focus = Gtk.EventControllerFocus.new()
        focus.connect('leave', lambda *_: self._schedule_close(view, commit=True))
        view.add_controller(focus)

        self._container = container
        self._view = view
        self._font_px = font_px
        self.reposition(
            screen_x,
            screen_y,
            width,
            height,
            font_px=font_px,
            font_family=eff_family,
            align=eff_align,
            dark=dark,
            text_color=text_color,
            bold=self._bold,
        )
        self._overlay.add_overlay(container)
        view.grab_focus()

        # Select all existing text on double-click so replacing is effortless (tldraw-style).
        if initial_text:
            start_it = buf.get_start_iter()
            end_it = buf.get_end_iter()
            buf.select_range(start_it, end_it)
        else:
            buf.place_cursor(buf.get_end_iter())

    def _apply_css(
        self,
        *,
        font_px: float,
        font_family: str = DEFAULT_FONT_FAMILY,
        dark: bool,
        text_color: str | None = None,
        bold: bool = False,
    ) -> None:
        if self._css_provider is None:
            return
        fg = text_color if text_color else (DEFAULT_DARK_STROKE_HEX if dark else DEFAULT_STROKE)
        css_family = FONT_FAMILY_TO_CSS.get(normalize_font_family(font_family), 'sans-serif')
        weight_css = 'font-weight: bold; ' if bold else ''
        css = (
            f'textview.chalkboard-inline-editor, '
            f'textview.chalkboard-inline-editor text {{ '
            f'background-color: transparent; '
            f'color: {fg}; '
            f'caret-color: {fg}; '
            f'font-family: {css_family}; '
            f'{weight_css}'
            f'font-size: {font_px:.2f}pt; '
            f'}}'
        )
        if hasattr(self._css_provider, 'load_from_string'):
            self._css_provider.load_from_string(css)
        else:
            self._css_provider.load_from_data(css.encode('utf-8'))

    def get_current_text(self) -> str:
        """Return the current text inside the active editor (empty if closed)."""
        return self._get_text()

    def _update_view_height(self, width: float, min_container_h: float) -> None:
        if self._container is None or self._view is None:
            return
        w = max(24, int(round(width)))
        text = self._get_text()
        one_line_h = max(24, int(math.ceil(self._font_px * (96.0 / 72.0) * 1.38)))
        measured_h = measure_wrapped_text_height(
            text if text else ' ',
            float(w),
            self._font_px,
            self._font_family,
            self._align,
        )
        # Symmetric 3px top + 3px bottom margin keeps text centered with zero upward jump.
        view_h = max(one_line_h, int(math.ceil(measured_h)) + 6)
        container_h = max(24, int(round(min_container_h)), view_h)
        self._container.set_size_request(w, container_h)
        self._view.set_size_request(w, view_h)
        if self._centered:
            self._view.set_valign(Gtk.Align.CENTER)
        else:
            self._view.set_valign(Gtk.Align.START)

    def reposition(
        self,
        screen_x: float,
        screen_y: float,
        width: float,
        height: float,
        *,
        font_px: float | None = None,
        font_family: str | None = None,
        align: str | None = None,
        dark: bool = False,
        text_color: str | None = None,
        bold: bool | None = None,
    ) -> None:
        """Update overlay geometry, font, and alignment without closing the editor."""
        if self._container is None or self._view is None:
            return
        w = max(24, int(round(width)))
        h = max(24, int(round(height)))
        self._container.set_margin_start(int(round(screen_x)))
        self._container.set_margin_top(int(round(screen_y)))
        eff_font = font_px if font_px is not None else self._font_px
        self._font_px = eff_font
        if font_family is not None:
            self._font_family = normalize_font_family(font_family)
        if align in ('left', 'center', 'right'):
            self._align = align
            self._view.set_justification(_gtk_justification(align))
        self._update_view_height(float(w), float(h))
        if text_color is not None:
            self._text_color = text_color
        if bold is not None:
            self._bold = bool(bold)
        if font_px is not None or font_family is not None or text_color is not None or bold is not None:
            self._apply_css(
                font_px=eff_font,
                font_family=self._font_family,
                dark=dark,
                text_color=self._text_color,
                bold=self._bold,
            )

    def _get_text(self) -> str:
        if self._view is None:
            return ''
        buf = self._view.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)

    def _on_buffer_changed(self, _buf) -> None:
        if self._closing:
            return
        if self._container is not None and self._view is not None:
            w = max(24, self._container.get_size_request()[0])
            h = max(24, self._container.get_size_request()[1])
            self._update_view_height(float(w), float(h))
        if self._on_change is not None:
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

    def _on_key_pressed(self, _ctrl, keyval: int, _keycode: int, state) -> bool:
        if keyval == Gdk.KEY_Escape:
            if self._view is not None:
                self._schedule_close(self._view, commit=True)
            return True
        primary_mask = Gdk.ModifierType.META_MASK if is_macos() else Gdk.ModifierType.CONTROL_MASK
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and bool(state & primary_mask):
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
        css_provider = self._css_provider
        callback = self._on_commit
        text = self._get_text()
        self._container = None
        self._view = None
        self._on_commit = None
        self._on_change = None
        self._css_provider = None

        if css_provider is not None:
            display = self._overlay.get_display()
            if display is not None:
                Gtk.StyleContext.remove_provider_for_display(display, css_provider)
        if container is not None:
            self._overlay.remove_overlay(container)
        self._closing = False
        if callback is not None:
            callback(text if commit else '')
