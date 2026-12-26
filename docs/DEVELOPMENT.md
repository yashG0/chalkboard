# Chalkboard Development Guide

This guide covers setting up a local development environment, running tests, building Flatpak/AppImage packages, and keeping the codebase aligned with Chalkboard's architecture.

## Requirements

- Python 3.11+
- Meson 1.0+ & Ninja
- GTK 4, Libadwaita 1, Pango, PyGObject (`python3-gi`), Pycairo (`python3-cairo`)
- Optional validation/test tools: `desktop-file-utils`, `appstreamcli`, `glib-compile-schemas`, `xvfb` (for real-input GUI regression tests)

## Architecture Rules

```text
src/chalkboard/
├── core/     # Pure Python data model, geometry, hit-testing, history, snapping, styles
│             # RULE: NEVER import gi, Gtk, Gdk, Adw, Pango, or cairo in core/
├── canvas/   # GTK4 DrawingArea widget, Cairo renderer, Pango text measurement & overlay
├── hud/      # Floating toolbar, zoom bar, Style Inspector, Preferences & Export dialogs
└── io/       # JSON, .chalk ZIP container, recovery, preferences, PNG & SVG exporters
```

- All document mutations should go through `Document.apply(changes)` so undo/redo and future sync share identical semantics.
- Every Python module added under `src/chalkboard/` must be listed in `src/meson.build` (enforced by `tests/test_reliability_v21.py`).
- Keep `meson.build`, `pyproject.toml`, and `src/chalkboard/config.py` versions identical (enforced by `tests/test_reliability_v21.py`).

## Local Build & Run

```bash
meson setup builddir --prefix="$PWD/builddir/_install"
meson compile -C builddir
meson install -C builddir
./builddir/_install/bin/chalkboard
```

## Testing & Validation

```bash
# Run full Meson checks (desktop file, schema, metainfo, unit tests)
meson test -C builddir --print-errorlogs

# Run unit tests directly
PYTHONPATH=src python3 -m unittest discover -s tests -v

# Run including Xvfb real-input GUI tests (if xvfb is installed)
xvfb-run -a meson test -C builddir --print-errorlogs
```

## Flatpak Builds

- **Local working tree (contributors):**
  ```bash
  flatpak-builder --user --install --force-clean flatpak-build build-aux/me.yashgaurkar.Chalkboard.local.json
  flatpak run me.yashgaurkar.Chalkboard
  ```
- **Reproducible release manifest (pinned remote tag/commit):**
  ```bash
  flatpak-builder --user --install --force-clean flatpak-build me.yashgaurkar.Chalkboard.json
  ```

## Release Checklist

1. Bump version in `meson.build`, `pyproject.toml`, `src/chalkboard/config.py`, `tests/test_smoke.py`, and add a `<release>` entry in `data/me.yashgaurkar.Chalkboard.metainfo.xml.in`.
2. Update `RELEASE_NOTES.md` and `README.md` if installation commands or known limitations changed.
3. Run `meson compile -C builddir`, `meson test -C builddir --print-errorlogs`, and test a clean Flatpak build.
4. Commit, tag (`vX.Y.Z`), and pin `me.yashgaurkar.Chalkboard.json` to the release tag/commit.
