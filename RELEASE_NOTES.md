# Chalkboard Release Notes

## v1.0.0 — First Stable Release (2026-12-26)

Chalkboard 1.0.0 is the first stable release of our lightweight, native infinite whiteboard for GNOME built with Python, GTK4, and Libadwaita.

### Features Included in 1.0.0
- **Infinite Canvas:** Smooth panning (middle-drag, `Space`+drag, two-finger scroll), zoom-to-cursor (`Ctrl`+scroll, pinch, `Ctrl+=`/`Ctrl+-`/`Ctrl+0`), floating zoom bar, and adaptive light/dark grid with origin axes.
- **Drawing Tools:** Select (`V`), Rectangle (`R`), Ellipse (`O`), Diamond (`D`), Line (`L`), Arrow (`A`) with shape-to-shape bindings, Freehand Pen (`P`) with RDP simplification and smooth curves, inline Text (`T`) with Pango rendering, and Eraser (`X`).
- **Selection & Manipulation:** Click/Shift+click, marquee selection, move, 8-handle resize, rotation handle, keyboard nudging, and z-order layer controls.
- **Undo / Redo & Clipboard:** Bounded command history (`Ctrl+Z`, `Ctrl+Shift+Z` / `Ctrl+Y`) with coalesced nudging and slider adjustments, undoable text edits, and in-app copy/cut/paste/duplicate (`Ctrl+C/X/V/D`).
- **Style Inspector:** Toggleable floating inspector with stroke/fill color swatches, stroke width, solid/dashed/dotted patterns, opacity slider, and layer ordering buttons.
- **Persistence & Recovery:** Versioned `.chalkboard.json` schema (`schema_version: 1`) with atomic saves, unsaved-change prompts, malformed/unsupported file error handling, and 30-second automatic recovery.
- **Export:** Standalone SVG and PNG (`1×`/`2×`/`3×`) export with optional transparent backgrounds, plus **Copy as PNG** to the system clipboard.
- **GNOME Integration:** Light/Dark/System theme switcher, categorized Keyboard Shortcuts dialog (`Ctrl+?`), toast notifications, native `Gtk.FileDialog` portals, custom SVG icons, and Flatpak package targeting `org.gnome.Platform//51`.

### Compatibility
- Documents saved by earlier schema v1 builds (including minimal `{schema_version: 1, name, camera, shapes}` payloads) open cleanly in `1.0.0`.

### Known Limitations
See [README.md](README.md#known-limitations).

---

## v0.9.1-rc.1 (Release Candidate)

- Fixed `Ctrl+Shift+Z` (redo) and `Ctrl+Shift+]` / `Ctrl+Shift+[` (layer front/back) handling for shifted keysyms (`Z`, `}`, `{`) on X11/Wayland.
- Coalesced Style Inspector slider drags into single undo steps.
- Made editing existing text shapes undoable via `UpdateTextCommand` and stopped empty-text commits on blank canvas from marking the board dirty.
- Tightened Flatpak permissions (removed `--share=network`) and aligned runtime version to `org.gnome.Platform//51`.
