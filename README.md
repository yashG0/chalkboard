<p align="center">
  <img src="data/icons/hicolor/scalable/apps/me.yashgaurkar.Chalkboard.svg" alt="Chalkboard Logo" width="128" height="128">
</p>

<h1 align="center">Chalkboard</h1>

<p align="center">A lightweight, native infinite whiteboard for GNOME built with Python, GTK4, and Libadwaita.</p>

## Screenshots

| Dark Theme | Light Theme |
|---|---|
| ![Chalkboard dark theme with Style Inspector](data/screenshots/inspector-dark.png) | ![Chalkboard light theme with Style Inspector](data/screenshots/inspector-light.png) |

| Shape Selection & Handles | Infinite Canvas & Grid |
|---|---|
| ![Drawing shapes with resize and rotation handles](data/screenshots/selection-dark.png) | ![Clean infinite canvas with adaptive grid](data/screenshots/canvas-dark.png) |

## Features

- **Infinite Canvas:** Smooth pan (middle-drag, `Space`+drag, two-finger scroll), cursor-anchored zoom (`Ctrl`+scroll, pinch, `Ctrl+=`/`Ctrl+-`/`Ctrl+0`), animated zoom-to-fit (`Ctrl+1`) / zoom-to-selection (`Ctrl+2`), floating zoom bar, edge autoscroll, and adaptive grid.
- **Drawing Tools (Floating Pill Toolbar):** Select (`V`), Rectangle (`R`), Ellipse (`O`), Diamond (`D`), Line (`L`), Curved Arrow (`A`) with border anchoring, binding previews & labels, Freehand Pen (`P`) with stylus pressure (`Gtk.GestureStylus`), Highlighter (`H`), Text (`T`), Frame (`F`), Sticky Note (`N`), and Eraser (`X`) with fading trail and batched undo.
- **Inline Multi-Line Shape Text:** Double-click inside any rectangle, ellipse, or diamond (filled or unfilled) to type directly inside it with live wrapping, auto-growing height, `Enter` newlines, `Esc`/click-outside commit, single-step undo, and multi-line SVG export.
- **Selection, Snapping & Organization:** Drag anywhere inside shapes or bounds, `Shift` constrain, `Alt`-drag duplicate, `Esc` gesture cancel, Tool Lock (`Q`), live snap guides (`Ctrl` to bypass), align/distribute, grouping (`Ctrl+G`/`Ctrl+Shift+G`), locking (`Ctrl+Shift+L`), 8-handle resize, rotation, and nudging.
- **Visual Style & Performance:** Toggleable Style Inspector with cohesive palettes, stroke width/style/opacity, deterministic hand-drawn sketchy mode with saved seed, and per-shape render cache (**p95 = 4.99 ms** panning 2,000 shapes).
- **Documents & Recovery:** `.chalk` ZIP container with content-addressed deduplicated PNG assets (backward-compatible with `.chalkboard.json`), image/text drag-and-drop & clipboard paste, Open from Files, `Gtk.RecentManager`, atomic saves, and 30-second automatic recovery.
- **Export & GNOME Integration:** SVG and PNG (`1×`/`2×`/`3×`) export with transparent backgrounds, Copy Selection as PNG/SVG, Light/Dark/System theme switcher, toast notifications, shortcuts dialog (`Ctrl+?`), and Flatpak packaging.

## Keyboard Shortcuts

| Action | Shortcut |
|---|---|
| Select / Rect / Ellipse / Diamond / Line | `V` / `R` / `O` / `D` / `L` |
| Arrow / Pen / Highlighter / Text | `A` / `P` / `H` / `T` |
| Frame / Sticky Note / Eraser / Tool Lock | `F` / `N` / `X` / `Q` |
| Edit text inside shape or on canvas | Double-click (`Enter` newline, `Esc` finish) |
| Pan canvas / Cancel gesture | Middle-drag or `Space`+drag / `Esc` |
| Zoom in / out / reset / fit / selection | `Ctrl+=` / `Ctrl+-` / `Ctrl+0` / `Ctrl+1` / `Ctrl+2` |
| Undo / Redo | `Ctrl+Z` / `Ctrl+Shift+Z` |
| Copy / Cut / Paste / Duplicate | `Ctrl+C` / `Ctrl+X` / `Ctrl+V` / `Ctrl+D` (`Alt`+drag) |
| Group / Ungroup / Lock / Unlock | `Ctrl+G` / `Ctrl+Shift+G` / `Ctrl+Shift+L` |
| Select All / Delete | `Ctrl+A` / `Delete` |
| Nudge / Large Nudge | Arrow keys / `Shift`+Arrow |
| Bring Forward / Front | `Ctrl+]` / `Ctrl+Shift+]` |
| Send Backward / Back | `Ctrl+[` / `Ctrl+Shift+[` |
| New / Open / Save / Save As | `Ctrl+N` / `Ctrl+O` / `Ctrl+S` / `Ctrl+Shift+S` |
| Export Dialog / Shortcuts / Quit | `Ctrl+E` / `Ctrl+?` / `Ctrl+Q` |

## Build & Run

### Meson (local prefix)

```bash
meson setup builddir --prefix="$PWD/builddir/_install"
meson compile -C builddir && meson install -C builddir
./builddir/_install/bin/chalkboard
```

### Flatpak

```bash
flatpak-builder --user --install --force-clean flatpak-build me.yashgaurkar.Chalkboard.json
flatpak run me.yashgaurkar.Chalkboard
```

### Tests

```bash
meson test -C builddir --print-errorlogs
# or directly:
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Known Limitations

- Single-line inline text editor (`Gtk.Entry`); multi-line editing and custom font families are post-1.0 candidates.
- Arrow bindings attach to shape centers rather than perimeter anchors.
- Clipboard copy/paste of shapes is currently in-app only; **Copy as PNG** uses the system clipboard.
- Spatial indexing is not yet enabled; very large boards (thousands of shapes) have not been benchmarked.
- Flathub submission is pending final review.

## License

GPL-3.0-or-later — see [COPYING](COPYING).
