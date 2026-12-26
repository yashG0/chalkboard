# Chalkboard Release Notes

## v0.9.1-rc.1 (Release Candidate)

First release candidate preparing Chalkboard for `v1.0.0`.

### Highlights
- Infinite canvas with smooth panning, cursor-anchored zooming, floating zoom bar, and adaptive light/dark grid.
- Complete drawing toolset: Select, Rectangle, Ellipse, Diamond, Line, Arrow (with shape-to-shape bindings), smoothed Freehand Pen, inline Text (Pango rendering), and Eraser.
- Selection and manipulation: single/multi/marquee selection, move, 8-handle resize, rotation handle, and keyboard nudging.
- Undo/redo command history with coalesced nudging and style slider adjustments, plus undoable text edits and layer ordering.
- Style Inspector with stroke/fill palettes, stroke width, solid/dashed/dotted patterns, opacity, and layer ordering.
- Versioned `.chalkboard.json` persistence with atomic writes, unsaved-change prompts, and automatic crash recovery.
- Standalone SVG and PNG (`1×`/`2×`/`3×`) export with transparent backgrounds and PNG clipboard copy.
- Native GNOME integration: theme switcher, shortcuts dialog (`Ctrl+?`), toast notifications, and Flatpak manifest updated to GNOME 51 runtime with minimal permissions (no network access).

### Bug Fixes in RC1
- Fixed `Ctrl+Shift+Z` (redo) and `Ctrl+Shift+]` / `Ctrl+Shift+[` (layer front/back) handling when shifted keysyms (`Z`, `}`, `{`) are delivered on X11/Wayland.
- Coalesced Style Inspector slider drags into single undo steps.
- Made editing existing text shapes undoable via `UpdateTextCommand` and stopped empty-text commits on blank canvas from marking the board dirty.
- Tightened Flatpak permissions and aligned runtime version to `org.gnome.Platform//51`.

### Known Limitations
See the **Known Limitations** section in [README.md](README.md).
