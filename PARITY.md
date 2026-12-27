# Chalkboard v2.7.0 — Cross-Platform Parity Matrix

> **Rules:**
> - Statuses are strictly `Pass`, `Fail`, or `Untested`.
> - A feature is `Pass` **only** if it was actually run on that OS.
> - Automated CI results do **not** count for manual hardware/desktop-integration checks.
> - `v2.7.0` must not be released while any core feature is `Fail` or `Untested`.
> - Baseline commit: `119a474` (`v2.6.1` + Phase 1 & Phase 2).
> - Latest CI run inspected: [`52113658927`](https://github.com/yashG0/chalkboard/actions/runs/52113658927) (`d70c4ab`): Linux **Pass**, macOS (Homebrew) **Pass**, Windows (MSYS2 UCRT64) **Fail** (needs raw log artifact `meson-test-log-windows` to inspect).

## Feature Parity (from `README.md`)

| Feature | Linux | Windows | macOS | How Checked / Notes |
|---|---|---|---|---|
| **Infinite canvas: pan & launch centering** | Pass | Untested | Untested | `tests/test_canvas_camera.py`, `tests/test_interaction.py` run via `meson test` on Linux (`DISPLAY=:0` / `WAYLAND_DISPLAY=wayland-0`). |
| **Infinite canvas: cursor-anchored zoom & animations** | Pass | Untested | Untested | `tests/test_canvas_camera.py`, `tests/test_perf_vsync.py` run via `meson test` on Linux. |
| **Trackpad two-finger scroll & pinch-to-zoom** | Untested | Untested | Untested | Requires physical trackpad check on each OS (not covered by automated tests). |
| **Edge autoscroll** | Pass | Untested | Untested | `tests/test_perf_vsync.py::test_autoscroll_velocity_scales_with_frame_delta` on Linux; live drag check pending on all OSes. |
| **Drawing tools: Select, Rect, Ellipse, Diamond, Line, Arrow, Pen, Highlighter, Text, Frame, Note, Eraser** | Pass | Untested | Untested | Core tool/shape/render tests run via `meson test` on Linux. Note: Database Cylinder (`B`) exists since `v2.5.0` and is also tested (`tests/test_cylinder_shape.py`), though `README.md` still omits it. |
| **Curved arrows with border anchoring & binding previews** | Pass | Untested | Untested | `tests/test_arrows_text.py`, `tests/test_advanced_tools.py`, `tests/test_v25.py` on Linux. |
| **Freehand stylus pressure (`Gtk.GestureStylus`)** | Untested | Untested | Untested | Unit tests cover pressure math, but hardware tablet stylus testing is pending on all 3 OSes. |
| **Inline multi-line text & line labels** | Pass | Untested | Untested | `tests/test_arrows_text.py`, `tests/test_text_options.py` on Linux. Real-input GUI tests (`tests/test_text_interaction_gui.py`) **skipped** locally (`Xvfb` not installed). |
| **Devanagari / Hindi text shaping & wrapping** | Pass | Untested | Untested | `tests/test_arrows_text.py` Pango wrap test includes Devanagari on Linux; live input-method (IME) entry pending on all 3 OSes. |
| **Text options (`Draw` / `Sans` / `Mono`, sizes, alignment)** | Pass | Untested | Untested | `tests/test_text_options.py` on Linux. Note: `README.md` still lists `Serif` instead of `Draw`. |
| **Bundled `Draw` font (`Shantell Sans Informal`) actually used** | Pass | Untested | Untested | `tests/test_text_options.py` verifies `FcConfigAppFontAddFile` registration on Linux; **fails/unimplemented** on Windows & macOS until non-`libfontconfig.so.1` loading is built and tested with Pango font verification. |
| **Selection, snapping, align/distribute, group/lock, resize, rotate, nudge** | Pass | Untested | Untested | `tests/test_snapping_org.py`, `tests/test_click_stability_v24.py`, `tests/test_interaction.py` on Linux. |
| **Visual style: Sketchy mode & render cache (GPU textures + 64 MB LRU)** | Pass | Untested | Untested | `tests/test_visual_style.py`, `tests/test_perf_v26.py`, `tests/test_v25.py` on Linux. |
| **Preferences dialog (color scheme, background, origin axes, corner radius, page mode)** | Pass | Untested | Untested | `tests/test_ui_v23.py` and `tests/test_reliability_v21.py` on Linux. |
| **`.chalk` ZIP container & backward-compat `.chalkboard.json`** | Pass | Untested | Untested | `tests/test_reliability_v21.py`, `tests/test_persistence.py` on Linux. Cross-OS `.chalk` round-trip not yet checked. |
| **Image / text drag-and-drop** | Untested | Untested | Untested | Requires manual desktop DnD check on all 3 OSes (including Finder/Explorer path handling). |
| **In-app shape copy/paste** | Pass | Untested | Untested | `tests/test_interaction.py` on Linux. |
| **System clipboard (Copy PNG / Selection PNG / SVG, Paste image/text)** | Untested | Untested | Untested | Requires manual copy/paste check to external apps on each OS. |
| **Atomic saves** | Pass | Untested | Untested | `tests/test_persistence.py`, `tests/test_reliability_v21.py` on Linux. |
| **30-second autosave & recovery file creation (`.chalk` & JSON)** | Pass | Untested | Untested | `tests/test_autosave_v261.py` runs real `ChalkboardWindow._on_autosave()` on Linux. |
| **Real kill-and-reopen Recover dialog** | Untested | Untested | Untested | Requires manual `pkill -9` / force-quit + reopen + click Recover check on all 3 OSes. |
| **PNG (`1×`/`2×`/`3×`) & SVG export (with transparent background)** | Pass | Untested | Untested | `tests/test_export.py`, `tests/test_text_options.py`, `tests/test_cylinder_shape.py` on Linux. |
| **Offline use (zero network required)** | Pass | Untested | Untested | App and bundled font work offline on Linux; Windows/macOS bundles not yet built. |

## OS-Native Integration Parity

| Integration | Linux | Windows | macOS | Current Code Reality / Notes |
|---|---|---|---|---|
| **Modifier keys (Cmd on macOS, Ctrl elsewhere)** | Pass | Untested | Fail | Hardcoded `<control>`, `<Control>`, `Ctrl+`, and `Gdk.ModifierType.CONTROL_MASK` in `app.py`, `window.py`, `canvas/widget.py`, `hud/zoom_bar.py`, `hud/inspector.py`, `src/window.ui`, `src/shortcuts-dialog.ui`. |
| **Window controls (native layout & styling)** | Pass | Untested | Untested | Uses `AdwHeaderBar` / `AdwApplicationWindow`; native macOS traffic lights / Windows titlebar behavior not yet tested. |
| **Native file dialogs (`Gtk.FileDialog`)** | Pass | Untested | Untested | Uses `Gtk.FileDialog` in `window.py` and `hud/export_dialog.py`; relies on GTK4 Windows/macOS backends. |
| **Data / config locations** | Pass | Fail | Fail | Hardcoded `XDG_DATA_HOME` / `~/.local/share` (`io/container.py`, `io/json.py`) and `XDG_CONFIG_HOME` / `~/.config` (`io/json.py`). Does not yet use `%APPDATA%` on Windows or `~/Library/Application Support` on macOS. |
| **Recent files (`Gtk.RecentManager`)** | Pass | Untested | Untested | Calls `Gtk.RecentManager.get_default().add_item(uri)` in `window.py`. GTK4 does not natively populate OS-level macOS Finder Recent Items or Windows Jump Lists via `Gtk.RecentManager` (GTK limitation — must be documented, not faked). |
| **File associations (`.chalk` double-click open)** | Pass | Fail | Fail | Only freedesktop MIME XML (`data/me.yashgaurkar.Chalkboard.xml`) + `.desktop` file exist. Windows installer registry keys and macOS `Info.plist` `CFBundleDocumentTypes` do not exist yet. |
| **System accent color (`Adw.StyleManager.get_accent_color_rgba`)** | Pass | Untested | Untested | Works with GNOME portal on Linux; needs verification on Windows/macOS GTK4 backends (falls back to `FALLBACK_ACCENT_RGBA` if unsupported). |
| **Locale & `SIGINT` startup (`src/chalkboard.in`)** | Pass | Fail | Untested | `src/chalkboard.in` unconditionally calls `locale.bindtextdomain()` / `locale.textdomain()`, which raise `AttributeError` on stock CPython on Windows (though MSYS2 Python may expose them). Also calls `signal.signal(signal.SIGINT, signal.SIG_DFL)`. |
| **Desktop / AppStream / D-Bus metadata (`data/meson.build`)** | Pass | Untested | Untested | `data/meson.build` unconditionally runs `appstreamcli validate`, `glib-compile-schemas`, installs `.desktop`, MIME XML, and D-Bus `.service` files. `desktop-file-validate` is guarded (`required: false`), `appstreamcli` uses `disabler: true`. |
| **Standalone installer / bundle** | Pass | Fail | Fail | Flatpak, AppImage, `.deb`, Arch `PKGBUILD`, Fedora `.spec` exist for Linux; no Windows installer or macOS `.app`/`.dmg` yet. |

## Known Documentation Drift Spotted During Audit
- `README.md` still says **Sans / Serif / Mono** instead of **Draw / Sans / Mono**, omits the **Database (Cylinder)** tool (`B`), and has `2.3.0` screenshot captions. (Left untouched in Phase 0.)
- `src/shortcuts-dialog.ui` also omits the **Database (Cylinder)** tool (`b`). (Left untouched in Phase 0.)
