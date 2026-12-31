# Chalkboard Release Notes

## v2.6.7 — Crash-Safe Atomic Saves & Exports (2026-12-31)

Hardens all file-writing paths against power loss and mid-write failures.

### Reliability
- **Crash-Safe `.chalk` Saves (`save_chalk`):** Streams the ZIP archive through `os.fdopen(fd, 'wb')`, flushes and `os.fsync()`s the finished temp file (including central directory) before `os.replace()`, and calls `fsync_directory()` on the parent directory on POSIX (skipped on Windows).
- **Shared Atomic Write Helpers:** Added `fsync_directory()` and `atomic_write_bytes()` in `src/chalkboard/io/json.py` and applied them across `save_document()`, `save_recovery()`, `save_preferences()`, `export_svg()`, and `export_png()`.
- **Failure Safety Tests:** Verified `fsync_tmp -> replace -> fsync_dir` ordering on POSIX, directory `fsync` skip on Windows, and intact original files with zero leftover `.tmp` files when write, `fsync`, or `replace` fails.

---

## v2.6.6 — Native Database Table, Dedicated Schema Panel & Text/Inspector Polish (2026-12-31)

Fixes inline text editing glitches, introduces a native Database Table shape with a dedicated right-side **Table Schema** panel, and redesigns the **Style** inspector into a cleaner sticky dock.

### Features
- **Native Database Table Shape (`G`):**
  - Renders a crisp solid rounded card with tinted header band, row dividers, `PK`/`FK`/`UQ` badges, column names, and right-aligned monospace types in both Cairo (clean & sketchy modes) and SVG/PNG exports.
  - Defaults to `Sans` font and a minimal single starter column (`PK id UUID`) so new tables stay compact and ready to build.
  - Cached as a vector `cairo.RecordingSurface` so small table typography stays razor-sharp at every zoom level, DPI, and pan offset.
  - Supports row-level arrow binding via normalized anchors so ER connectors stay pinned to specific fields as tables move.
  - Selected unlocked tables show an on-canvas **`+ Add field`** pill directly below the bottom edge (never included in exports).
- **Dedicated Right-Side `Table Schema` Panel:**
  - Automatically appears opposite the `Style` panel when a single table is selected (and hides in Focus Mode or on blank click).
  - Pins the header (with live field count badge), **Table Name** input, and full-width sticky **`Add field`** footer button — even with 20+ columns, adding fields never scrolls or jumps.
  - Scrollable field cards include name, `↑`/`↓` reorder, delete, editable monospace `TYPE` input with quick SQL type picker (`UUID`, `INT`, `BIGINT`, `TEXT`, `VARCHAR`, `BOOL`, `TIMESTAMPTZ`, `JSONB`), and color-coded `PK`/`FK`/`UQ` constraint dropdown.
  - Active row highlights with an accent bar both in the panel and on the canvas table; pressing `Enter` jumps to the next row or adds & focuses a new field on the last row.
- **Redesigned Sticky `Style` Inspector:**
  - Fixed cleanly to the top-left (matching `Table Schema`, non-draggable) with circular borderless color swatches, sunken segmented pill tracks (`Line`, `Edges`, `Text`, `Layers`, `Align`, `Distribute`), inline `Width`/`Opacity` value readouts, and compact dividers.

### Fixes
- **Sticky Note & Shape Text Colors While Editing:** `TextEditorOverlay` now matches Cairo's exact rendered ink (`#242426` dark ink on yellow sticky notes instead of white-on-yellow, bold header text on tables, and resolved stroke color on other shapes).
- **Symmetric Inline Text Alignment:** Set symmetric `3px` top/bottom margins on `Gtk.TextView` to eliminate the `~3px` upward jump when entering edit mode.
- **Multi-Line Text Clipping & tldraw-Style Auto-Sizing:** Removed the single-line height clamp (`min(h, min_line_h)`), auto-expanded standalone text horizontally while typing (preserving manually wrapped width on re-edit), and added `Ctrl+Enter` (`Cmd+Enter` on macOS) to commit while `Enter` inserts newlines.
- **Table `font_family` Serialization Bug:** Moved `font_family` serialization outside the `if self.text:` guard in `Shape.to_dict()` so tables preserve `Sans`/`Mono` across drag-commit, undo/redo, copy/paste, and `.chalk` save/reopen.
- **Cylinder Text Auto-Grow:** Fixed Cylinder shapes missing from `commit_text` and `apply_text_options` auto-grow height lists.
- **GTK4 Slider Warning:** Set explicit `margin: -5px` on compact inspector sliders to prevent negative minimum-size warnings.

---

## v2.6.5 — New App Icon & Cross-Platform Icon Packaging (2026-12-28)

Replaces the application icon across Linux, Windows, and macOS with the new three-chalk emblem.

### Changes
- **New Colour & Symbolic SVGs:** Replaced `me.yashgaurkar.Chalkboard.svg` and `me.yashgaurkar.Chalkboard-symbolic.svg` at their existing hicolor paths.
- **Windows & macOS Icons:** Generated multi-size `packaging/windows/chalkboard.ico` (`16`–`256` px) and `packaging/macos/Chalkboard.icns` (`16`–`1024` px) from the new colour SVG, and wired them into `build-windows.sh`, `chalkboard.iss` (installer, shortcuts, and `.chalk` file icon), and `build-macos.sh`.
- **Refreshed About Screenshot:** Updated `data/screenshots/about-dark.png` to show `v2.6.5` with the new icon.

---

## v2.6.4 — Distraction-Free Focus Mode Exit Icon (2026-12-28)

Follow-up polish release refining Focus Mode's exit control.

### Changes
- **Icon-Only Exit Control:** Replaced the wide `"Exit Focus Mode"` top text pill with a compact, translucent `32×32` circular `view-restore-symbolic` button (`opacity: 0.72`, `1.0` on hover, accessible label + tooltip).
- **Edge-Only Trigger & 2s Hold:** Narrowed the hover reveal trigger from `y <= 32px` to touching the very top edge (`y <= 10px`, hides past `y > 56px`), and holds the icon visible for at least 2 seconds after entering Focus Mode or touching the edge (stays open while hovered).

---

## v2.6.3 — Native Focus Mode, Fullscreen & UI Polish (2026-12-28)

Adds distraction-free Focus Mode matching standard GNOME/Libadwaita apps, `F11` fullscreen, and fixes several UI/state glitches.

### Features
- **Native Focus Mode (`Ctrl+Shift+F` / `⇧⌘F`):** Uses `AdwToolbarView` (`set_reveal_top_bars(False)` and `set_extend_content_to_top_edge(True)`) to present an edge-to-edge canvas with all floating chrome hidden (toolbar, zoom bar, status pill, and inspector).
- **Top-Edge Hover Reveal:** Moving or entering near the top edge (`y <= 32px`, suppressed during active pointer drags) slides down a rounded **Exit Focus Mode** pill (`Gtk.Revealer`, `SLIDE_DOWN`); moving down (`y > 72px`) or leaving hides it smoothly.
- **Fullscreen (`F11`):** Added stateful `win.fullscreen` action and **View** section in the main menu alongside a headerbar Focus Mode toggle button. `Esc` closes the inspector first, then exits Focus Mode. Updated the keyboard shortcuts dialog.

### Fixes
- **Toast / Toolbar Overlap:** Lifted `Adw.Toast` notifications `66px` above the bottom floating toolbar in normal mode (`.chalkboard-toolbar-visible`); restores default bottom position in Focus Mode.
- **Inspector Button Default:** Fixed `inspector_button` starting active (`True` → `False`) when the inspector is hidden.
- **Compact Breakpoint Leak:** Guarded `_set_compact_layout()` so resizing across `900px` in Focus Mode never re-shows the status pill.
- **Stale Autosave Retry Timer:** Cleared `_autosave_first_deferred` and cancelled `_autosave_retry_id` when clearing recovery or loading a document.
- **Platform-Aware Tooltips:** Replaced hardcoded `Ctrl+1` / `Ctrl+2` tooltips in `StatusPill` with `format_shortcut()`.
- **GTK4 Deprecations:** Replaced `Gtk.CssProvider.load_from_data()` with `load_from_string()` (with compatibility fallback).

---

## v2.6.2 — Faster Autosave, Revision-Keyed Spatial Index & Cleanup (2026-12-28)

Performance, reliability, and documentation update.

### Performance & Reliability
- **Explicit Autosave Snapshots (`Document.clone()`):** Replaced `copy.deepcopy()` on the GTK main thread in `ChalkboardWindow._on_autosave()` with explicit `Document.clone()` / `Shape.clone(new_id=False)` (copies `style`, `points`, `pressures`, and `start_anchor`/`end_anchor` tuples independently). Measured median snapshot time drops from `6.60 → 1.74 ms` (500 mixed, `3.8×`), `26.65 → 7.74 ms` (2,000 mixed, `3.4×`), `147.76 → 46.97 ms` (10,000 mixed, `3.1×`), and `131.04 → 43.89 ms` (10,000 labelled rectangles, `3.0×`).
- **Gesture-Safe Autosave Deferral:** Defers autosave while a pointer gesture or inline text edit is active (2 s retry, capped at 60 s). Forced saves after 60 s fold live uncommitted text (existing shapes or brand-new standalone text) into the snapshot without closing the editor or mutating UI state.
- **Revision-Keyed `SpatialGrid`:** Replaced per-frame 10-field signature scanning in `SpatialGrid.ensure_indexed()` with `(document.uid, document.revision)` (immune to GC `id()` reuse) and bumped `revision` across `Document.apply()`, `update_bindings()`, and every live gesture mutation. Measured on `perf_10000.chalk` (90 pan frames, `1280×720` @ `85 Hz`, AMD Radeon Renoir, GTK `4.24.2` Wayland):
  - `VulkanRenderer`: `ensure_indexed()` `2.62 → 0.0048 ms` (**~546×**), `do_snapshot()` CPU p50 / p95 `3.13 / 3.77 → 0.45 / 0.64 ms` (**~7.0×**).
  - `GLRenderer`: `ensure_indexed()` `2.02 → 0.0020 ms` (**~1,010×**), `do_snapshot()` CPU p50 / p95 `2.41 / 2.58 → 0.36 / 0.43 ms` (**~6.7×**).

### Docs & Cleanup
- Documented the **GNOME 51 runtime** requirement (`org.gnome.Platform/x86_64/51`) and install commands for machines without Flathub configured (release bundles do not embed `runtime-repo=`).
- Updated `README.md` and `PARITY.md` with measured `10,000`-shape `do_snapshot()` CPU times (including culling), replacing the stale `2,000`-shape `4.99 ms` figure.
- Refreshed all four `data/screenshots/*.png` captures from current `v2.6.x` GTK4 UI.
- Renamed CI jobs `spike-windows` → `test-windows` and `spike-macos` → `test-macos` in `.github/workflows/ci.yml`.

---

## v2.6.1 — Autosave Hotfix & Spatial Index Fix (2026-12-27)

Hotfix release fixing broken autosave / crash recovery introduced in `v2.6.0`.

### Fixes
- **Autosave & Crash Recovery Restored:** `ChalkboardWindow._on_autosave()` previously called nonexistent `Document.from_dict(self.canvas.document.to_dict())`, raising `AttributeError` and preventing any recovery file from being written. Snapshots now use `copy.deepcopy(self.canvas.document)` on the main thread, with file writes remaining on the `"chalkboard-autosave"` worker thread.
- **`SpatialGrid` Signature Completeness:** Included `stroke_width`, `start_arrow`, and `end_arrow` in `SpatialGrid._shape_signature()` so bounding-box changes trigger re-indexing accurately.
- **Benchmark Correction:** Corrected the `v2.6.0` `10,000`-shape culling note — the earlier `0.032 ms` / `141×` figure timed only `query_indices()`, not `ensure_indexed() + query`. On `10,000` shapes, warm `ensure_indexed() + query` is `1.273 ms` vs. `4.582 ms` linear (**`3.6×` faster**), while cold index build + query is `14.248 ms` and query-only is `0.032 ms`.

---

## v2.6.0 — Memory Efficiency, Background Autosave & Spatial Indexing (2026-12-27)

Performance, stability, and UX polish release tuned for all Linux devices (including low-RAM laptops, Raspberry Pi, and HiDPI displays).

### Performance & Reliability
- **~50% Less Shape-Cache RAM:** `ShapeRenderCache` immediately releases the intermediate Cairo `ImageSurface` once uploaded to a GPU `Gdk.MemoryTexture` (zero duplicate pixel buffers).
- **64 MB Byte-Budgeted LRU Cache:** True LRU eviction capped by real byte footprint instead of raw shape count (`4,096`), protecting 4 GB / 8 GB devices and `2×`/`3×` HiDPI setups.
- **Per-Frame Zoom Rebuild Budget:** Sudden zoom jumps (`1.0×` → `2.0×`) keep displaying smoothly scaled GPU textures while upgrading at most `20` shapes per frame (`8.07 ms` vs. `397 ms` burst hitch on 500 shapes).
- **Background Autosave & Crash Recovery:** Offloaded `.chalk` ZIP / JSON writes and `fsync` to a serialized daemon worker thread with a generation guard so cleared/saved boards can never be resurrected.
- **Uniform-Grid Spatial Index (`SpatialGrid`):** Pure-Python `256 px` spatial grid speeds up warm `10,000`-shape culling (`ensure_indexed() + query`) from `4.582 ms` → **`1.273 ms`** (**`3.6×` faster**; `0.032 ms` query-only, `14.248 ms` cold build + query), plus tighter padding around boxed text textures.

### Bug Fixes & UX
- Fixed `Adw.AboutDialog` What's New parsing error by replacing unsupported `<b>` tags with `<em>` and `<code>`.
- Fixed text-edit ghost box shift caused by calling `append_cairo()` inside a transformed `Gtk.Snapshot` node.
- Enabled tldraw-style multi-selection dragging from anywhere inside the dashed orange selection box.

---

## v2.5.0 — GPU Rendering, Draw Font, Database Shape & tldraw Arrows (2026-12-27)

Major quality, performance, and diagramming upgrade.

### Highlights
- **GPU-Accelerated Canvas Path:** Cached per-shape `Gdk.MemoryTexture` uploads composited directly onto GTK4's GPU scene graph (`Gtk.Snapshot.append_texture`), single-pass culling/layer bucketing, zoom hysteresis (`0.40×`–`1.45×`), and **VSync frame-clock animations** (`add_tick_callback`) with refresh-rate-independent autoscroll.
- **Bundled `Draw` Default Font:** Replaced `Serif` with the SIL OFL **Shantell Sans Informal** handwritten font bundled offline (`data/fonts/`) and made **`Draw`** the default (`Draw | Sans | Mono`). Legacy `'serif'` documents map cleanly to `'draw'`.
- **Database (Cylinder) Shape (`B`):** New cylinder shape with clean + hand-drawn sketchy rendering, top-cap divider arc, body-centered inline text, cap-aware arrow anchoring, toolbar icon, and PNG/SVG export.
- **tldraw-Style Arrow Behavior:** Bound shapes sitting side-by-side or stacked now route straight across their overlap midline instead of slanting between mismatched centers; selected arrows/lines show minimal endpoint circles (filled when bound) and a bend handle instead of a 9-handle box; tiny floating arrowheads are hidden below `10 px`.
- **Style Inspector Polish:** Fixed drag stutter/oscillation by mapping pointer coordinates into the stationary overlay, and locked collapsed/expanded width (`242 px`).
- **What's New Page:** Added native release notes inside the Libadwaita About dialog.

---

## v2.4.0 — Click Stability & Interaction Polish (2026-12-27)

Bug-fix and refinement release eliminating accidental shape shifts when clicking objects.

### Fixes & Refinements
- **4 px Drag Threshold:** Clicking shapes (even with slight mouse/trackpad jitter) no longer shifts coordinates, flashes snap guides, starts autoscroll, marks the board dirty, or pushes phantom undo steps.
- **No Self-Snapping to Bound Arrows:** Excluded connectors bound to any moving shape from `compute_snap()` targets so clicking or dragging a diamond/box never snaps it onto its own attached arrow.
- **Deferred Alt-Drag & Bend Handle Guard:** Alt-clicking without dragging no longer clones shapes in place, and clicking an arrow's bend handle without dragging won't flatten its curve.
- **Metadata & Packaging Polish:** Added `gi.require_version` guards to `status_pill.py` and `preferences_dialog.py`, updated AppStream `<branding>` to Chalkboard logo green (`#26735a` / `#46b38f`), and pinned metainfo screenshot URLs to an immutable commit.

---

## v2.3.0 — UI Refinements (2026-12-26)

Refinement release making the workspace more flexible, visually cohesive across light and dark modes, and easier to navigate.

### Highlights
- **Repositionable & Collapsible Inspector:** Drag the inspector by its new slim header bar anywhere inside the canvas with automatic viewport clamping on resize, or fold it down to a single compact header strip without losing its position or state.
- **Optional Page / Frame Mode:** Toggle a subtle centered sheet boundary (`16:9 Slide`, `A4 Landscape`, `A4 Portrait`, or `Square`) in **Preferences (`Ctrl+,`)**. Off by default so the unlimited canvas remains unchanged; strictly visual with zero impact on drawing, hit-testing, or objects outside the page.
- **Dark & Light Theme Consistency:** Centralized shared canvas, stroke, note, and fallback-accent color tokens in `core/style.py`; unified the inspector with the frosted `.chalkboard-dock` surface; made SVG Frame exports dark-mode aware; and continued following the live GNOME system accent color across GTK4/Libadwaita.
- **About Dialog:** Added a clickable **GitHub Repository** link (`https://github.com/yashG0/chalkboard`) alongside the existing website, issue tracker, author, icon, and GPL-3.0 license.

---

## v2.2.0 — Dock Redesign & Rounded Shapes (2026-12-26)

Visual polish release introducing a modern icon dock, quick-view navigation popover, status pill, and configurable rounded shape corners.

### Highlights
- **Grouped Icon Tool Dock:** Replaced text labels with 4 logical groups (**Select**, **Shapes**, **Ink**, **Content**), custom 18×18 Cairo symbolic vector icons, corner shortcut key badges (`V`–`F`), frosted pill styling, and a tighter compact breakpoint (`900px`).
- **Zoom & View Popover:** Clicking the zoom percentage opens quick actions for **Zoom In (`Ctrl+=`)**, **Zoom Out (`Ctrl+-`)**, **Reset to 100% (`Ctrl+0`)**, **Zoom to Fit (`Ctrl+1`)**, and **Zoom to Selection (`Ctrl+2`)**.
- **Minimal Status Pill:** Subtle bottom-right chip showing `Empty` / `N objects` / `N selected` (click to zoom to selection or fit all objects).
- **Rounded Shapes & Corner Radius Preference:** Subtle rounded corners on rectangles, diamonds, frames, and sticky notes across canvas, PNG, and SVG exports, with a new **Corner Radius** control in **Preferences (`Ctrl+,`)** clamped safely to **0–16 px** (default `8 px`) and per-shape proportional bounds so small shapes never distort.

---

## v2.1.0 — Quality, Reliability & Distribution (2026-12-26)

Stability, data-safety, and distribution release focused on making Chalkboard more dependable to build, package, and use across Linux desktops.

### Fixes & Reliability
- **Embedded Image Export:** Added `assets` support to `export_png()`, `export_svg()`, and the Export dialog so exported PNG/SVG files always include embedded images.
- **Bound Arrow Undo/Redo:** Tracked arrow binding and endpoint changes inside `Document.apply()` inverses and `DeleteShapesCommand` so undoing a shape deletion restores attached arrows' exact bindings and endpoints.
- **`.chalk` Crash Recovery:** Upgraded autosave recovery to save `.chalk` archives when a board contains embedded images (while continuing to load legacy `.chalkboard.json` recovery files).
- **Inline Text Editor Flushing:** Automatically commits any active inline text edit before Save, Save As, New, Open, Export, Copy PNG/SVG, and window close.
- **Safe File Opening & Camera Preservation:** Routed CLI / Files `do_open()` through the unsaved-changes confirmation dialog and prevented initial idle centering from overwriting an opened board's saved camera view.
- **Diagnostics & Durable Writes:** Added `fsync` on atomic JSON/preferences writes and logged warnings via Python `logging` instead of silently ignoring I/O errors in autosave, recovery cleanup, preferences saving, and recent-files registration.

### Packaging, CI & Docs
- Replaced the machine-specific `file://` path in `me.yashgaurkar.Chalkboard.json` with a reproducible remote GitHub source, and added `build-aux/me.yashgaurkar.Chalkboard.local.json` for local contributor builds.
- Added `.chalk` MIME type definition (`data/me.yashgaurkar.Chalkboard.xml`) and `MimeType=application/x-chalkboard;` in the desktop entry.
- Added `src/chalkboard/hud/preferences_dialog.py` to `po/POTFILES.in` and updated project descriptions for Linux.
- Added GitHub Actions CI (`.github/workflows/ci.yml`) running Meson configure/compile/staging install, metadata validation, and `xvfb-run meson test`.
- Added `tests/test_reliability_v21.py` covering export with assets, bound-arrow undo/redo, `.chalk` recovery, corrupted archives, 1,500-shape stress round-trips, version consistency, `core/` import boundaries, and `src/meson.build` module completeness.
- Added [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) contributor & release guide.

---

## v2.0.0 — Fluid Native Whiteboard (2026-12-26)

Chalkboard 2.0.0 delivers a fluid, offline-first native whiteboard experience for GNOME with no accounts, servers, or cloud dependencies.

### Highlights
- **Fluid Interaction:** Drag anywhere inside filled or unfilled shapes, `Shift` constrain (square/circle/45°/15°), `Alt`-drag duplicate, `Esc` gesture cancel, Tool Lock (`Q`), animated zoom-to-fit (`Ctrl+1`) / zoom-to-selection (`Ctrl+2`) respecting reduced motion, edge autoscroll, and batched eraser undo.
- **Curved Arrows & Inline Multi-Line Text:** Bendable quadratic arrows with border anchoring, binding preview highlights, and midpoint labels; double-click inside any rectangle, ellipse, or diamond for a zoom-aligned multi-line `Gtk.TextView` editor (`Enter` newline, `Esc` / click-outside keeps text, one undo step, live height growth, and multi-line `<tspan>` SVG export).
- **Freehand & Pen:** `Gtk.GestureStylus` pressure-sensitive variable-width strokes, iterative pressure-aligned RDP simplification, translucent Highlighter (`H`), and fading eraser trail.
- **Snapping & Organization:** Live snap guides (`Ctrl` to bypass), align/distribute controls, groups (`Ctrl+G`/`Ctrl+Shift+G`), locks (`Ctrl+Shift+L`), Frames (`F`), and Sticky Notes (`N`).
- **GNOME Integration & `.chalk` Container:** ZIP-based `.chalk` format with content-addressed deduplicated PNG assets (backward-compatible with `.chalkboard.json`), drag-and-drop / clipboard paste for images & text, copy selection as PNG/SVG, Open from Files, and `Gtk.RecentManager`.
- **Visual Style & Performance:** Floating bottom-center pill toolbar, cohesive palette, deterministic hand-drawn sketchy mode with saved seed, and per-shape `cairo.RecordingSurface` render cache (**p95 = 4.99 ms** panning 2,000 shapes at 1280×720).

### Release Fixes Included in 2.0.0
- Fixed dragging newly created unfilled rectangles, ellipses, and diamonds from their interior (and corners of a single selected shape's bounds) while preserving resize/rotate handle priority.
- Upgraded inline text editing to multi-line `Gtk.TextView` with dead-center shape alignment, exact `pt` font-size parity, live Pango-measured height growth, and zero-lag visibility on open.
- Added tldraw-style text options (**Sans / Serif / Mono**, **S / M / L / XL**, **Left / Center / Right**) with mixed-selection state, live editing updates, and SVG/PNG parity.
- Added transparent stroke cutouts for line and arrow labels (straight and curved) so the grid stays visible while typing and in exports.
- Fixed double-click gesture grouping/ordering, `focus::leave` crash, Frame title placement/editing, bound-arrow preservation during Align/Distribute, Sticky Note style collision, standalone `TEXT` scaling/wrapping resize, and Wayland PNG clipboard copy (`set_content`).
- Added live GNOME system accent color support, neutral grey origin axes, on-demand contextual Style Inspector (`Esc`/blank-click dismiss), responsive `Adw.Breakpoint` layout with scrollable toolbar, exact launch centering, and a native **Preferences** dialog (`Ctrl+,`) for theme and canvas background (Grid / Dots / Solid + Origin Axes toggle).

### Full Format Compatibility
Opens all `1.x` `.chalkboard.json` / `.json` boards and `.chalk` archives without data loss.

---

## v1.0.0 — First Stable Release (2026-12-26)
Initial stable release with infinite canvas, geometric shapes, arrows, freehand drawing, selection/manipulation, undo/redo, JSON persistence, and SVG/PNG export.
