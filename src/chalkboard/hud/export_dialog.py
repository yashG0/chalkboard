# SPDX-License-Identifier: GPL-3.0-or-later
"""Export options dialog for SVG and PNG output."""

from gi.repository import Adw, Gdk, GLib, Gtk

from ..core.document import Document
from ..io.png import export_png, export_png_bytes
from ..io.svg import export_svg


def show_export_dialog(
    parent: Adw.ApplicationWindow,
    document: Document,
    *,
    dark: bool = False,
    assets: dict[str, bytes] | None = None,
    corner_radius: float = 8.0,
    on_error=None,
) -> None:
    """Present an ``Adw.Dialog`` to export ``document`` as PNG or SVG."""
    dialog = Adw.Dialog.new()
    dialog.set_title('Export Board')
    dialog.set_content_width(360)

    toolbar = Adw.ToolbarView()
    header = Adw.HeaderBar()
    toolbar.add_top_bar(header)

    group = Adw.PreferencesGroup()

    format_row = Adw.ComboRow.new()
    format_row.set_title('Format')
    format_model = Gtk.StringList.new(['PNG', 'SVG'])
    format_row.set_model(format_model)
    group.add(format_row)

    scale_row = Adw.ComboRow.new()
    scale_row.set_title('PNG Scale')
    scale_model = Gtk.StringList.new(['1×', '2×', '3×'])
    scale_row.set_model(scale_model)
    scale_row.set_selected(1)  # default 2×
    group.add(scale_row)

    transparent_row = Adw.SwitchRow.new()
    transparent_row.set_title('Transparent Background')
    group.add(transparent_row)

    def _on_format_changed(_row, _param) -> None:
        scale_row.set_sensitive(format_row.get_selected() == 0)

    format_row.connect('notify::selected', _on_format_changed)

    buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    buttons.set_halign(Gtk.Align.END)
    buttons.set_margin_top(12)

    copy_btn = Gtk.Button.new_with_label('Copy PNG')
    save_btn = Gtk.Button.new_with_label('Export…')
    save_btn.add_css_class('suggested-action')
    buttons.append(copy_btn)
    buttons.append(save_btn)

    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    content.set_margin_start(18)
    content.set_margin_end(18)
    content.set_margin_top(12)
    content.set_margin_bottom(18)
    content.append(group)
    content.append(buttons)

    toolbar.set_content(content)
    dialog.set_child(toolbar)

    def _selected_scale() -> int:
        return int(scale_row.get_selected()) + 1

    def _on_copy(_btn) -> None:
        try:
            png_data = export_png_bytes(
                document,
                scale=_selected_scale(),
                transparent=transparent_row.get_active(),
                dark=dark,
                assets=assets,
                corner_radius=corner_radius,
            )
            display = parent.get_display()
            if display is not None:
                provider = Gdk.ContentProvider.new_for_bytes('image/png', GLib.Bytes.new(png_data))
                display.get_clipboard().set_content(provider)
        except Exception as exc:
            if on_error is not None:
                on_error('Could Not Copy PNG', str(exc))
            return
        dialog.close()

    def _on_export(_btn) -> None:
        is_png = format_row.get_selected() == 0
        ext = '.png' if is_png else '.svg'
        scale = _selected_scale()
        transparent = transparent_row.get_active()
        dialog.close()

        file_dialog = Gtk.FileDialog.new()
        file_dialog.set_title('Export Board')
        file_dialog.set_initial_name(f'{document.name}{ext}')

        def _on_save_done(dlg, result) -> None:
            try:
                gfile = dlg.save_finish(result)
            except GLib.Error:
                return
            path_str = gfile.get_path()
            if not path_str:
                return
            try:
                if is_png:
                    export_png(
                        path_str,
                        document,
                        scale=scale,
                        transparent=transparent,
                        dark=dark,
                        assets=assets,
                        corner_radius=corner_radius,
                    )
                else:
                    export_svg(
                        path_str,
                        document,
                        transparent=transparent,
                        dark=dark,
                        assets=assets,
                        corner_radius=corner_radius,
                    )
            except Exception as exc:
                if on_error is not None:
                    on_error('Export Failed', str(exc))

        file_dialog.save(parent, None, _on_save_done)

    copy_btn.connect('clicked', _on_copy)
    save_btn.connect('clicked', _on_export)
    dialog.present(parent)
