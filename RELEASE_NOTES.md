# Chalkboard Release Notes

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
