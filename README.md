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

- **Infinite Canvas:** Smooth pan (middle-drag, `Space`+drag, two-finger scroll), cursor-anchored zoom (`Ctrl`+scroll, pinch, `Ctrl+=`/`Ctrl+-`/`Ctrl+0`), floating zoom bar, and adaptive background grid.
- **Drawing Tools:** Select (`V`), Rectangle (`R`), Ellipse (`O`), Diamond (`D`), Line (`L`), Arrow (`A`), Freehand Pen (`P`) with RDP simplification and smooth curves, Text (`T`) with inline editing & Pango rendering, and Eraser (`X`).
- **Selection & Manipulation:** Click/Shift+click, marquee selection, move, 8-handle resize, rotation handle, keyboard nudging (Arrow / `Shift`+Arrow), and shape-to-shape arrow bindings.
- **History & Clipboard:** Full undo/redo (`Ctrl+Z`, `Ctrl+Shift+Z` / `Ctrl+Y`) with coalesced nudging and slider drags, copy/cut/paste/duplicate (`Ctrl+C/X/V/D`), and layer ordering (`Ctrl+]`/`Ctrl+[`, `Ctrl+Shift+]`/`Ctrl+Shift+[`).
- **Styling:** Toggleable Style Inspector with stroke/fill swatches, stroke width, solid/dashed/dotted patterns, opacity, and layer order controls.
- **Documents & Recovery:** Versioned JSON format (`.chalkboard.json`), atomic saves, New/Open/Save/Save As (`Ctrl+N/O/S/Shift+S`), dirty-state prompts, and 30-second automatic crash recovery.
- **Export:** Standalone SVG and PNG (`1×`/`2×`/`3×`) export with optional transparent background, plus **Copy as PNG** to clipboard (`Ctrl+E` for export dialog).
- **GNOME Integration:** Light/Dark/System theme switcher, toast notifications, keyboard shortcuts dialog (`Ctrl+?`), native `Gtk.FileDialog` portals, and Flatpak packaging.

## Keyboard Shortcuts

| Action | Shortcut |
|---|---|
| Select / Rect / Ellipse / Diamond / Line | `V` / `R` / `O` / `D` / `L` |
| Arrow / Freehand Pen / Text / Eraser | `A` / `P` / `T` / `X` |
| Pan canvas | Middle-drag or `Space`+drag |
| Zoom in / out / reset | `Ctrl+=` / `Ctrl+-` / `Ctrl+0` |
| Undo / Redo | `Ctrl+Z` / `Ctrl+Shift+Z` |
| Copy / Cut / Paste / Duplicate | `Ctrl+C` / `Ctrl+X` / `Ctrl+V` / `Ctrl+D` |
| Select All / Delete | `Ctrl+A` / `Delete` |
| Nudge / Large Nudge | Arrow keys / `Shift`+Arrow |
| Bring Forward / Front | `Ctrl+]` / `Ctrl+Shift+]` |
| Send Backward / Back | `Ctrl+[` / `Ctrl+Shift+[` |
| New / Open / Save / Save As | `Ctrl+N` / `Ctrl+O` / `Ctrl+S` / `Ctrl+Shift+S` |
| Export Dialog | `Ctrl+E` |
| Shortcuts Dialog / Quit | `Ctrl+?` / `Ctrl+Q` |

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
