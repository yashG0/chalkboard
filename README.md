# Chalkboard

A native infinite whiteboard for GNOME, built with Python, GTK4, and Libadwaita.

## Development

### Prerequisites

- Python 3.11+
- Meson >= 1.0.0 and Ninja
- GTK4 and Libadwaita (`python-gobject`, `gtk4`, `libadwaita`)
- Cairo and Pango

### Build and Run

```bash
# Configure (first time only)
meson setup builddir --prefix="$PWD/builddir/_install"

# Compile and install
meson compile -C builddir && meson install -C builddir

# Run
./builddir/_install/bin/chalkboard
```

### Run Tests

```bash
meson test -C builddir --print-errorlogs
```

Or run the core unit tests directly without Meson:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

### Project Layout

- `src/chalkboard/core/` — GTK-independent core logic (camera, shapes, document, history, geometry)
- `src/chalkboard/canvas/` — GTK4 canvas widget, rendering, grid, input, and tools
- `src/chalkboard/hud/` — Toolbar, inspector, zoom bar, and dialogs
- `src/chalkboard/io/` — JSON persistence and SVG/PNG export
- `tests/` — Automated unit tests

See [roadmap.md](roadmap.md) and [sketchboard-plan.md](sketchboard-plan.md) for details.

## License

GPL-3.0-or-later — see [COPYING](COPYING).
