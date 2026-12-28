<p align="center">
  <img src="data/icons/hicolor/scalable/apps/me.yashgaurkar.Chalkboard.svg" alt="Chalkboard Logo" width="128" height="128">
</p>

<h1 align="center">Chalkboard</h1>

<p align="center">A lightweight, native infinite whiteboard for Linux built with Python, GTK4, and Libadwaita.</p>

<p align="center">
  <a href="https://chalkboard.yashgaurkar.me/">Website</a> ·
  <a href="https://github.com/yashG0/chalkboard/releases">Releases</a> ·
  <a href="https://github.com/yashG0/chalkboard/issues">Report a Bug</a>
</p>

## Screenshots

| Dark Theme | Light Theme |
|---|---|
| ![Chalkboard v2.6.2 dark theme with Backend Services frame, shapes, Database cylinder, and labeled arrows](data/screenshots/canvas-dark.png) | ![Chalkboard v2.6.2 light theme with adaptive ink and floating toolbar](data/screenshots/canvas-light.png) |

| Style Inspector | About Chalkboard 2.6.5 |
|---|---|
| ![Chalkboard collapsible Style Inspector in light mode](data/screenshots/inspector-light.png) | ![About Chalkboard 2.6.5 dialog with the new three-chalk icon](data/screenshots/about-dark.png) |

## Features

- **Infinite Canvas:** Smooth pan (middle-drag, `Space`+drag, two-finger scroll), cursor-anchored zoom (`Ctrl`+scroll, pinch, `Ctrl+=`/`Ctrl+-`/`Ctrl+0`), animated zoom-to-fit (`Ctrl+1`) / zoom-to-selection (`Ctrl+2`), floating zoom bar, edge autoscroll, exact launch centering, and neutral grey origin axes.
- **Drawing Tools (Responsive Floating Toolbar):** Select (`V`), Rectangle (`R`), Ellipse (`O`), Diamond (`D`), Database / Cylinder (`B`), Line (`L`), Curved Arrow (`A`) with border anchoring & binding previews, Freehand Pen (`P`) with stylus pressure (`Gtk.GestureStylus`), Highlighter (`H`), Text (`T`), Frame (`F`), Sticky Note (`N`), and Eraser (`X`) with fading trail and batched undo. The toolbar scrolls cleanly on narrow windows and lifts the zoom bar above it via `Adw.Breakpoint`.
- **Inline Multi-Line Text & Line Labels:** Double-click inside any rectangle, ellipse, diamond, cylinder, note, frame title, or line/arrow (straight or curved) to edit live with a multi-line `Gtk.TextView`. Line/arrow labels sit dead-center with a transparent stroke cutout so the grid shows right through. Pango measures exact wrapped height (including wide letters and Devanagari/Hindi) and auto-grows boxes. Resizing standalone text scales font size from corners and wraps from side handles.
- **Text Options:** Choose **Draw / Sans / Mono** (defaulting to the bundled SIL OFL **Shantell Sans Informal** `Draw` font), **S / M / L / XL**, and **Left / Center / Right** alignment from the Style Inspector without closing the active editor; choices apply as one undo step and are remembered for new shapes. Matches across editor, canvas, PNG, and SVG exports.
- **Selection, Snapping & Organization:** Drag anywhere inside filled or unfilled shapes, `Shift` constrain, `Alt`-drag duplicate, `Esc` gesture cancel, Tool Lock (`Q`), live snap guides (`Ctrl` to bypass), align/distribute (keeping bound arrows attached to their shapes), grouping (`Ctrl+G`/`Ctrl+Shift+G`), locking (`Ctrl+Shift+L`), 8-handle resize, rotation, and nudging.
- **Visual Style & GNOME Integration:** Follows your live **GNOME system accent color** across selection overlays, handles, swatch rings, toolbar, and inspector controls. On-demand contextual Style Inspector (hidden by default; `Esc` or clicking blank canvas dismisses it; theme-accurate swatches; symbolic align/distribute icons). Single-stroke organic **Sketchy** mode with saved seed, plus a per-shape GPU texture render cache (`do_snapshot()` CPU incl. culling on 10,000 mixed shapes, 1280×720 @ 85 Hz, AMD Radeon Renoir, GTK 4.24.2 Wayland: **p50 = 0.45 ms / p95 = 0.64 ms** on `VulkanRenderer`, **p50 = 0.36 ms / p95 = 0.43 ms** on `GSK_RENDERER=gl`; see [PARITY.md](PARITY.md#performance)).
- **Preferences (`Ctrl+,`):** Native Libadwaita dialog for Color Scheme (Follow System / Light / Dark) and Canvas Background (**Grid**, **Dots**, or **Solid (No Grid)**) plus Show Origin Axes, saved automatically to `$XDG_CONFIG_HOME/chalkboard/preferences.json`.
- **Documents, Export & Recovery:** `.chalk` ZIP container with content-addressed deduplicated PNG assets (backward-compatible with `.chalkboard.json`), image/text drag-and-drop & smart clipboard paste, Open from Files, `Gtk.RecentManager`, atomic saves, 30-second automatic recovery, SVG/PNG (`1×`/`2×`/`3×`) export with transparent backgrounds, and Wayland-compatible Copy as PNG / Copy Selection as PNG & SVG.

## Keyboard Shortcuts

| Action | Shortcut |
|---|---|
| Select / Rect / Ellipse / Diamond / Database / Line | `V` / `R` / `O` / `D` / `B` / `L` |
| Arrow / Pen / Highlighter / Text | `A` / `P` / `H` / `T` |
| Frame / Sticky Note / Eraser / Tool Lock | `F` / `N` / `X` / `Q` |
| Edit text inside shape, line, arrow, or frame | Double-click (`Enter` newline, `Esc` finish) |
| Pan canvas / Cancel gesture or close Inspector | Middle-drag or `Space`+drag / `Esc` |
| Zoom in / out / reset / fit / selection | `Ctrl+=` / `Ctrl+-` / `Ctrl+0` / `Ctrl+1` / `Ctrl+2` |
| Undo / Redo | `Ctrl+Z` / `Ctrl+Shift+Z` |
| Copy / Cut / Paste / Duplicate | `Ctrl+C` / `Ctrl+X` / `Ctrl+V` / `Ctrl+D` (`Alt`+drag) |
| Group / Ungroup / Lock / Unlock | `Ctrl+G` / `Ctrl+Shift+G` / `Ctrl+Shift+L` |
| Select All / Delete | `Ctrl+A` / `Delete` |
| Nudge / Large Nudge | Arrow keys / `Shift`+Arrow |
| Bring Forward / Front | `Ctrl+]` / `Ctrl+Shift+]` |
| Send Backward / Back | `Ctrl+[` / `Ctrl+Shift+[` |
| New / Open / Save / Save As | `Ctrl+N` / `Ctrl+O` / `Ctrl+S` / `Ctrl+Shift+S` |
| Export Dialog / Preferences / Shortcuts / Quit | `Ctrl+E` / `Ctrl+,` / `Ctrl+?` / `Ctrl+Q` |

## Build & Run

### Flatpak

Requires the **GNOME 51 runtime** (`org.gnome.Platform/x86_64/51`). The `Chalkboard-2.6.5-x86_64.flatpak` release bundle embeds a `runtime-repo=` reference pointing to Flathub (`https://dl.flathub.org/repo/flathub.flatpakrepo`), so Flatpak can pull the runtime automatically on most systems.

```bash
# Install from the release bundle:
flatpak install --user Chalkboard-2.6.5-x86_64.flatpak
flatpak run me.yashgaurkar.Chalkboard

# If the install fails (Flathub not configured automatically):
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user flathub org.gnome.Platform//51

# Or build from the reproducible release manifest:
flatpak-builder --user --install --force-clean flatpak-build me.yashgaurkar.Chalkboard.json
flatpak run me.yashgaurkar.Chalkboard

# Or build from your local working tree (contributors):
flatpak-builder --user --install --force-clean flatpak-build build-aux/me.yashgaurkar.Chalkboard.local.json
```

### Debian / Ubuntu / Linux Mint (`.deb`)

```bash
sudo apt install ./chalkboard_2.6.5_all.deb
```

### AppImage

```bash
./Chalkboard-2.6.5-x86_64.AppImage
```

*(Uses the host system's Python 3, GTK 4, Libadwaita, Cairo, and Pango libraries. For a fully self-contained package, use Flatpak.)*

### Arch Linux / CachyOS (`PKGBUILD`)

```bash
cd packaging/aur
makepkg -si
```

### Fedora (`RPM spec`)

A Fedora Copr-ready spec file is available at [`packaging/rpm/chalkboard.spec`](packaging/rpm/chalkboard.spec).

### Meson (local prefix)

```bash
meson setup builddir --prefix="$PWD/builddir/_install"
meson compile -C builddir && meson install -C builddir
./builddir/_install/bin/chalkboard
```

### Tests

```bash
meson test -C builddir --print-errorlogs
# or directly:
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Documentation

- [Release Notes](RELEASE_NOTES.md)
- [Development Guide](docs/DEVELOPMENT.md)
- [Project Docs & Roadmaps](docs/)

## Known Limitations

- The AppImage bundles Chalkboard's code and assets only (relies on host Python 3, GTK 4, and Libadwaita).
- Shape-to-shape copy/paste is in-app; **Copy as PNG**, **Copy Selection as PNG**, and **Copy Selection as SVG** use the system clipboard.
- Real-input GUI regression tests in `tests/test_text_interaction_gui.py` require `Xvfb` and skip when it is not installed.
- Drawing-tablet hardware stylus testing and Flathub submission are still pending.

## License

GPL-3.0-or-later — see [COPYING](COPYING).
