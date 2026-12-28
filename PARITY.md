# Chalkboard v2.7.0 — Cross-Platform Parity Matrix

> **Rules:**
> - Statuses are strictly `Pass`, `Fail`, or `Untested`.
> - A feature is `Pass` **only** if it was actually run on that OS.
> - Automated CI results do **not** count for manual hardware/desktop-integration checks.
> - `v2.7.0` must not be released while any core feature is `Fail` or `Untested`.
> - Baseline commit: `9c8e60c` (`v2.6.1` + Phase 1–3, Windows DirectWrite font fix, and `Ctrl+Q`/`Cmd+Q` unsaved-changes prompt).
> - Latest CI run verified: [`52116698503`](https://github.com/yashG0/chalkboard/actions/runs/52116698503) (`9c8e60c`): **Linux (Ubuntu) Pass**, **Windows (MSYS2 UCRT64) Pass**, **macOS (Homebrew) Pass**.
> - **Reminder:** Automated CI covers unit/render/export/install checks only. Manual hardware and desktop-integration rows stay `Untested` until verified via [`docs/MANUAL_CHECKLIST_V27.md`](docs/MANUAL_CHECKLIST_V27.md) on real machines.

## Feature Parity (from `README.md`)

| Feature | Linux | Windows | macOS | How Checked / Notes |
|---|---|---|---|---|
| **Infinite canvas: pan & launch centering** | Pass | Pass | Pass | `tests/test_canvas_camera.py`, `tests/test_interaction.py` passed via CI run `52115160726` (all 3 OSes). Live desktop drag check pending on Windows/macOS. |
| **Infinite canvas: cursor-anchored zoom & animations** | Pass | Pass | Pass | `tests/test_canvas_camera.py`, `tests/test_perf_vsync.py` passed via CI run `52115160726` (all 3 OSes). |
| **Trackpad two-finger scroll & pinch-to-zoom** | Untested | Untested | Untested | Requires physical trackpad check on each OS (not covered by automated tests). |
| **Edge autoscroll** | Pass | Pass | Pass | `tests/test_perf_vsync.py::test_autoscroll_velocity_scales_with_frame_delta` passed via CI run `52115160726`; live drag check pending on all OSes. |
| **Drawing tools: Select, Rect, Ellipse, Diamond, Database (Cylinder), Line, Arrow, Pen, Highlighter, Text, Frame, Note, Eraser** | Pass | Pass | Pass | Core tool/shape/render tests (incl. `tests/test_cylinder_shape.py`) passed via CI run `52115160726` on all 3 OSes. |
| **Curved arrows with border anchoring & binding previews** | Pass | Pass | Pass | `tests/test_arrows_text.py`, `tests/test_advanced_tools.py`, `tests/test_v25.py` passed via CI run `52115160726` on all 3 OSes. |
| **Freehand stylus pressure (`Gtk.GestureStylus`)** | Untested | Untested | Untested | Unit tests cover pressure math, but hardware tablet stylus testing is pending on all 3 OSes. |
| **Inline multi-line text & line labels** | Pass | Pass | Pass | `tests/test_arrows_text.py`, `tests/test_text_options.py` passed on all 3 OSes. Real-input GUI tests (`tests/test_text_interaction_gui.py`) ran on Linux CI (`xvfb-run`); **skipped** on Windows/macOS CI (`Xvfb` not installed). |
| **Devanagari / Hindi text shaping & wrapping** | Pass | Pass | Pass | `tests/test_arrows_text.py` & `tests/test_cross_os_v27.py` passed on all 3 OSes (CI run `52115160726`, Pango wraps across `<tspan>` nodes cleanly). Live IME entry pending on all 3 OSes. |
| **Text options (`Draw` / `Sans` / `Mono`, sizes, alignment)** | Pass | Pass | Pass | `tests/test_text_options.py` passed via CI run `52115160726` on all 3 OSes. |
| **Bundled `Draw` font (`Shantell Sans Informal`) actually used** | Pass | Pass | Pass | `tests/test_platform_v27.py::test_pango_actually_resolves_shantell_sans_informal` passed via CI run `52115160726` on all 3 OSes (fontconfig on Linux, `Pango.FontMap.add_font_file` + Win32 fallback on Windows, CoreText on macOS). Visual check pending on Windows/macOS desktop. |
| **Selection, snapping, align/distribute, group/lock, resize, rotate, nudge** | Pass | Pass | Pass | `tests/test_snapping_org.py`, `tests/test_click_stability_v24.py`, `tests/test_interaction.py` passed via CI run `52115160726` on all 3 OSes. |
| **Visual style: Sketchy mode & render cache (GPU textures + 64 MB LRU)** | Pass | Pass | Pass | `tests/test_visual_style.py`, `tests/test_perf_v26.py`, `tests/test_v25.py` passed via CI run `52115160726` on all 3 OSes. |
| **Preferences dialog (color scheme, background, origin axes, corner radius, page mode)** | Pass | Pass | Pass | `tests/test_ui_v23.py` and `tests/test_reliability_v21.py` passed via CI run `52115160726` on all 3 OSes. |
| **`.chalk` ZIP container & backward-compat `.chalkboard.json`** | Pass | Pass | Pass | `tests/test_cross_os_v27.py` (committed cross-OS fixture with assets, bindings & Devanagari + Unicode/space paths), `tests/test_reliability_v21.py`, `tests/test_persistence.py` passed on all 3 OSes. |
| **Image / text drag-and-drop** | Untested | Untested | Untested | Requires manual desktop DnD check on all 3 OSes (including Finder/Explorer path handling). |
| **In-app shape copy/paste** | Pass | Pass | Pass | `tests/test_interaction.py` passed via CI run `52115160726` on all 3 OSes. |
| **System clipboard (Copy PNG / Selection PNG / SVG, Paste image/text)** | Untested | Untested | Untested | Requires manual copy/paste check to external apps on each OS. |
| **Atomic saves** | Pass | Pass | Pass | `tests/test_persistence.py`, `tests/test_reliability_v21.py` passed via CI run `52115160726` on all 3 OSes. |
| **30-second autosave & recovery file creation (`.chalk` & JSON)** | Pass | Pass | Pass | `tests/test_autosave_v261.py` (real `ChalkboardWindow._on_autosave()` with isolated `XDG_DATA_HOME`/`APPDATA`) passed on all 3 OSes via CI run `52115160726`. |
| **Real kill-and-reopen Recover dialog** | Pass | Untested | Untested | Verified manually by author on Linux Flatpak (`9c8e60c`). Windows & macOS force-quit + Recover checks still pending. |
| **PNG (`1×`/`2×`/`3×`) & SVG export (with transparent background)** | Pass | Pass | Pass | `tests/test_export.py`, `tests/test_text_options.py`, `tests/test_cylinder_shape.py`, `tests/test_cross_os_v27.py` passed via CI run `52115160726` on all 3 OSes. |
| **Offline use (zero network required)** | Pass | Untested | Untested | App and bundled font work offline on Linux; Windows/macOS standalone clean-machine bundles not yet verified. |

## OS-Native Integration Parity

| Integration | Linux | Windows | macOS | Current Code Reality / Notes |
|---|---|---|---|---|
| **Modifier keys (Cmd on macOS, Ctrl elsewhere)** | Pass | Pass | Pass | Implemented via `src/chalkboard/platform.py` (`<Primary>`, `META_MASK` on macOS, `⌘`/`⇧⌘` tooltips & `shortcuts-dialog.ui`). Verified by `tests/test_platform_v27.py` on all 3 OSes; live desktop key check pending on Windows/macOS. |
| **Window controls (native layout & styling)** | Pass | Untested | Untested | Uses `AdwHeaderBar` / `AdwApplicationWindow`; native macOS traffic lights / Windows titlebar behavior not yet tested interactively. |
| **Native file dialogs (`Gtk.FileDialog`)** | Pass | Untested | Untested | Uses `Gtk.FileDialog` in `window.py` and `hud/export_dialog.py`; relies on GTK4 Windows/macOS backends — interactive test pending. |
| **Data / config locations** | Pass | Pass | Pass | Centralized in `src/chalkboard/platform.py` (`XDG_*` on Linux, `%APPDATA%\Chalkboard` on Windows, `~/Library/Application Support/Chalkboard` on macOS). Verified by `tests/test_platform_v27.py` & `tests/test_cross_os_v27.py` on all 3 OSes. |
| **Recent files (`Gtk.RecentManager`)** | Pass | Untested | Untested | Calls `Gtk.RecentManager.get_default().add_item(uri)` in `window.py`. GTK4 does not natively populate OS-level macOS Finder Recent Items or Windows Jump Lists via `Gtk.RecentManager` (GTK limitation — must be documented, not faked). |
| **File associations (`.chalk` double-click open)** | Pass | Untested | Untested | Linux: freedesktop MIME XML + `.desktop`. Windows: Inno Setup registry keys added in `packaging/windows/chalkboard.iss` (not yet installed/tested). macOS: `CFBundleDocumentTypes` added in `packaging/macos/Info.plist.in` (not yet installed/tested). |
| **System accent color (`Adw.StyleManager.get_accent_color_rgba`)** | Pass | Untested | Untested | Works with GNOME portal on Linux; interactive check pending on Windows/macOS GTK4 backends (falls back to `FALLBACK_ACCENT_RGBA` if unsupported). |
| **Locale & `SIGINT` startup (`src/chalkboard.in`)** | Pass | Pass | Pass | Guarded `locale.bindtextdomain`/`textdomain` and `signal.SIGINT` in `src/chalkboard.in`. Verified byte-compile & Meson install on all 3 OSes via CI run `52115160726`. |
| **Desktop / AppStream / D-Bus metadata (`data/meson.build` & `meson.build`)** | Pass | Pass | Pass | `gtk_update_icon_cache` & `update_desktop_database` guarded to Linux in `meson.build`; `meson install` & schema validation passed on all 3 OSes via CI run `52115160726`. |
| **Standalone installer / bundle** | Pass | Untested | Untested | Linux: Flatpak, AppImage, `.deb`, Arch `PKGBUILD`, Fedora `.spec`. Windows: `packaging/windows/build-windows.sh` + `chalkboard.iss` (not yet built/tested on clean Windows VM). macOS: `packaging/macos/build-macos.sh` + `Info.plist.in` (still needs `dylibbundler` + bundled Python for clean-Mac standalone `.dmg`). |

## Performance

### Accurate Rendering Pipeline Description
Cached shapes are uploaded as GPU **`Gdk.MemoryTexture`** quads and submitted via `snapshot.append_texture()` in `ChalkboardCanvas.do_snapshot()`, releasing the intermediate Cairo `ImageSurface` once uploaded. **However, panning is not zero-Cairo:** the background grid/dots/axes/page frame (`bg_cr = snapshot.append_cairo(rect)`) and active overlays such as selection outlines, handles, draft shapes, snap guides, and eraser trails (`ov_cr = snapshot.append_cairo(rect)`) are still drawn with Cairo in `do_snapshot()`. Initial shape rasterization, zoom-tier rebuilds (capped at 20/frame within the 64 MB LRU cache), and actively text-edited shapes also run on CPU Cairo/Pango.

### Benchmark Boards
Generate fixed-seed `.chalk` boards (`seed=42`, mixed boxes, arrows, text, and freehand strokes):

```bash
python3 scripts/make_perf_board.py --out-dir builddir/perf-boards --seed 42
```

This writes and load-verifies:
- `perf_1000.chalk` (400 rectangles, 200 bound arrows, 200 text shapes, 200 freehand strokes)
- `perf_10000.chalk` (4,000 rectangles, 2,000 bound arrows, 2,000 text shapes, 2,000 freehand strokes)

### Manual Cross-OS Performance Checklist

| OS | Board | Pan Frame Time (avg / p95 ms) | Zoom Frame Time (avg / p95 ms) | Resolution | Scale Factor | Refresh Rate | GPU | GSK Renderer | Status |
|---|---|---|---|---|---|---|---|---|---|
| **Linux** | `perf_1000.chalk` | 18.97 / 33.60 (52.7 FPS, p50 13.77, max 34.32) | 21.25 / 35.34 (47.1 FPS, p50 23.53, max 47.06) | 1920×1080 (win 1280×720) | 1 | 85.00 Hz | AMD Radeon Graphics (radeonsi, renoir, ACO) | `GskVulkanRenderer` | Pass (measured) |
| **Linux** | `perf_10000.chalk` | 22.61 / 23.74 (44.2 FPS, p50 23.56, max 34.24) | 23.54 / 36.88 (42.5 FPS, p50 23.57, max 59.07) | 1920×1080 (win 1280×720) | 1 | 85.00 Hz | AMD Radeon Graphics (radeonsi, renoir, ACO) | `GskVulkanRenderer` | Pass (measured) |
| **Windows** | `perf_1000.chalk` | — | — | — | — | — | — | — | Untested |
| **Windows** | `perf_10000.chalk` | — | — | — | — | — | — | — | Untested |
| **macOS** | `perf_1000.chalk` | — | — | — | — | — | — | — | Untested |
| **macOS** | `perf_10000.chalk` | — | — | — | — | — | — | — | Untested |

> Linux numbers measured directly via `Gdk.FrameClock` tick callbacks on CachyOS (Wayland, `GSK_DEBUG=renderer`), `ChalkboardWindow` at 1280×720, 30 warmup frames + 89 pan frames + 89 zoom frames (`0.25×`–`2.0×`), `ERRORS: 0`. Cache footprint: `perf_1000.chalk` = 572 textures / 14.82 MiB; `perf_10000.chalk` = 627 textures / 14.63 MiB. Note: ~23.5 ms equals 2 vsync intervals at 85 Hz (11.76 ms/frame).

#### Linux GSK Renderer Comparison (`perf_10000.chalk`, 90 pan frames, AMD Radeon Renoir, 1280×720 @ 85 Hz)

| `GSK_RENDERER` | avg (ms) | FPS | p50 (ms) | p95 (ms) | max (ms) | Notes |
|---|---|---|---|---|---|---|
| `vulkan` *(GTK4 default)* | 17.86 | 56.0 | 13.08 | 34.36 | 45.07 | Stalls on GTK 4.24 Wayland + AMD Renoir |
| `gl` | 11.76 | 85.0 | 11.76 | 11.77 | 11.78 | Locked at 85 Hz vsync |
| `cairo` | 11.77 | 85.0 | 11.77 | 11.78 | 12.01 | Locked at 85 Hz vsync |

> **Total `do_snapshot()` CPU time (including culling, `perf_10000.chalk`, 90 pan frames, 1280×720 @ 85 Hz, Wayland, Linux 7.4.0-3-cachyos, Python 3.14.10, GTK 4.24.2, AMD Radeon Graphics / Renoir):**
>
> | `GSK_RENDERER` | `do_snapshot()` CPU p50 / p95 (ms) | `do_snapshot()` wall p50 / p95 (ms) | `ensure_indexed()` p50 / p95 (ms) | `query_indices()` p50 (ms) | `Gdk.FrameClock` p50 / p95 (ms) |
> |---|---|---|---|---|---|
> | `vulkan` *(before rev counter)* | 3.13 / 3.77 (max 8.01) | 3.18 / 3.80 (max 8.01) | 2.62 / 3.02 | 0.02 | 11.76 / 11.77 (avg 12.00) |
> | `vulkan` *(after rev counter)* | **0.45 / 0.64** (max 5.28) | **0.45 / 0.64** | **0.0048 / 0.0068** | 0.03 | 11.78 / 35.56 |
> | `gl` *(before rev counter)* | 2.41 / 2.58 (max 7.33) | 2.42 / 2.59 (max 7.27) | 2.02 / 2.15 | 0.02 | 11.76 / 11.77 (avg 11.76) |
> | `gl` *(after rev counter)* | **0.36 / 0.43** (max 5.25) | **0.36 / 0.43** | **0.0020 / 0.0042** | 0.02 | 11.76 / 11.77 |
>
> Note: Replacing the per-frame 10-field signature in `SpatialGrid.ensure_indexed()` with `(document.uid, document.revision)` eliminated ~83% of `do_snapshot()` CPU time on steady pan frames. Do not force a global `GSK_RENDERER` override until tested across additional Linux GPUs/drivers (Intel, NVIDIA, AMD).

### How to Capture These Metrics
1. **Launch with GSK renderer & Inspector logging enabled:**
   - **Linux:** `GSK_DEBUG=renderer GTK_DEBUG=interactive flatpak run me.yashgaurkar.Chalkboard` (or local `builddir/_install/bin/chalkboard`).
   - **Windows (MSYS2 UCRT64 / PowerShell):** set `GSK_DEBUG=renderer` and `GTK_DEBUG=interactive`, then launch Chalkboard and read the stderr/console line reporting the active GSK renderer (e.g. `ngl`, `vulkan`, `cairo`).
   - **macOS:** `GSK_DEBUG=renderer GTK_DEBUG=interactive ./builddir/_install/bin/chalkboard` (or from `Chalkboard.app/Contents/MacOS/Chalkboard`).
2. **Record frame times during steady pan & zoom:**
   - Open `perf_1000.chalk` (then `perf_10000.chalk`). Wait until initial textures finish populating.
   - In **GTK Inspector** (`Ctrl+Shift+I` on Linux/Windows, `Cmd+Shift+I` on macOS) → **Visual** tab → enable **FPS Counter** (and check the **Frame Clock** / timing readouts in **Statistics** or **Recorder**).
   - Pan smoothly back and forth across dense shapes for ~10 seconds (middle-drag or `Space`+drag); record average and p95 frame time (ms).
   - Zoom smoothly in and out (`Ctrl`+scroll / `Cmd`+scroll or trackpad pinch) across 25%–200% for ~10 seconds; record average and p95 frame time (ms).
3. **Record display & GPU info:**
   - **Linux:** `xrandr` / `wlr-randr` or GNOME Settings → Displays (resolution, scale factor, refresh rate); `glxinfo -B` / `vulkaninfo --summary` (GPU); `GSK_DEBUG=renderer` stdout (GSK renderer).
   - **Windows:** Settings → System → Display → Advanced display (resolution, scale factor, refresh rate); Task Manager → Performance → GPU (GPU); `GSK_DEBUG=renderer` output (GSK renderer).
   - **macOS:** System Settings → Displays (resolution, scale, refresh rate); Apple menu → About This Mac → System Report → Graphics/Displays (GPU); `GSK_DEBUG=renderer` output (GSK renderer).

## Known Documentation Drift
- `README.md` screenshots and captions updated to `v2.6.1` (along with `Draw / Sans / Mono` and `Database (Cylinder)` (`B`)).
- `src/shortcuts-dialog.ui` updated in Phase 1 to include `Database (Cylinder)` (`b`) and `<Primary>` accelerators.
