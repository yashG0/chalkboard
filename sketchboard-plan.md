# Chalkboard

**A native infinite whiteboard for GNOME.**

Chalkboard is a lightweight, native Linux whiteboard and diagramming application built with Python, GTK4, and Libadwaita.

It provides an infinite canvas where you can sketch ideas, create diagrams, connect shapes, write notes, and organize your thoughts.

Inspired by tools like Excalidraw and tldraw, Chalkboard aims to bring a simple, distraction-free whiteboarding experience to the GNOME desktop.

## Goals

- Native GNOME experience using GTK4 and Libadwaita.
- Infinite canvas with smooth pan and zoom.
- Simple tools for drawing shapes, arrows, and freehand sketches.
- Text annotations and diagram creation.
- Undo and redo support.
- Save and reopen documents using JSON.
- Export boards to SVG and PNG.
- Lightweight application without Electron or Chromium.

## Technology Stack

| Component | Technology |
|---|---|
| Language | Python |
| UI toolkit | GTK4 |
| GNOME integration | Libadwaita |
| Rendering | GTK Snapshot / GSK |
| 2D drawing | Cairo |
| Text rendering | Pango |
| Build system | Meson |
| Package format | Flatpak |
| Document format | JSON |

## Features

### Infinite Canvas
- Pan across an unrestricted workspace.
- Zoom in and out.
- Zoom towards the mouse cursor.
- Adaptive grid rendering.

### Drawing Tools
- Rectangle
- Ellipse
- Diamond
- Line
- Arrow
- Freehand drawing
- Text

### Selection and Editing
- Select individual or multiple objects.
- Move, resize, and rotate objects.
- Marquee selection.
- Keyboard-based nudging.
- Copy and paste.

### Styling
- Fill and stroke colors.
- Stroke width.
- Opacity.
- Different line styles.
- Layer ordering.

### Document Management
- Create, open, and save boards.
- JSON-based document format.
- Schema versioning.
- Automatic recovery.
- SVG and PNG export.

## Project Structure

```text
chalkboard/
├── pyproject.toml
├── meson.build
├── meson_options.txt
├── me.yashgaurkar.Chalkboard.json
│
├── data/
│   ├── desktop/
│   ├── metainfo/
│   ├── gschemas/
│   ├── resources/
│   └── icons/
│
├── src/
│   └── chalkboard/
│       ├── __init__.py
│       ├── main.py
│       ├── app.py
│       ├── window.py
│       ├── config.py
│       │
│       ├── core/
│       │   ├── math.py
│       │   ├── camera.py
│       │   ├── document.py
│       │   ├── shape.py
│       │   ├── style.py
│       │   ├── geometry.py
│       │   ├── hit_test.py
│       │   ├── spatial_index.py
│       │   ├── freehand.py
│       │   ├── rough.py
│       │   └── history.py
│       │
│       ├── canvas/
│       │   ├── widget.py
│       │   ├── renderer.py
│       │   ├── grid.py
│       │   ├── input.py
│       │   ├── tools.py
│       │   └── text_overlay.py
│       │
│       ├── hud/
│       │   ├── toolbar.py
│       │   ├── inspector.py
│       │   ├── zoom_bar.py
│       │   └── export_dialog.py
│       │
│       └── io/
│           ├── json.py
│           └── svg.py
│
└── tests/
```

The core logic should remain as independent from GTK as practical. This makes geometry, camera transformations, document operations, and undo/redo easier to test.

## Rendering Approach

Chalkboard will use GTK4's rendering infrastructure rather than relying on a browser-based canvas.

- GTK4 provides the application UI and custom canvas widget.
- GSK and GtkSnapshot handle the rendering pipeline.
- Cairo handles 2D drawing operations where appropriate.
- Pango handles text layout and rendering.

The first implementation will prioritize correctness and responsiveness over ambitious performance targets.

Performance optimizations such as spatial indexing will be introduced when profiling demonstrates a need.

## Camera Model

The canvas uses world coordinates, while GTK renders using screen coordinates.

The basic transformation is:

```python
screen_x = (world_x - camera.x) * camera.zoom
screen_y = (world_y - camera.y) * camera.zoom
```

The inverse transformation converts pointer positions into world coordinates.

The camera is responsible for:
- Translation.
- Zoom.
- World-to-screen conversion.
- Screen-to-world conversion.
- Zooming around the pointer position.

## Document Format

Chalkboard uses a versioned JSON document format.

Example:

```json
{
  "schema_version": 1,
  "name": "Untitled Board",
  "camera": {
    "x": 0,
    "y": 0,
    "zoom": 1.0
  },
  "shapes": [
    {
      "id": "shape-001",
      "type": "rectangle",
      "x": 100,
      "y": 100,
      "width": 200,
      "height": 120,
      "style": {
        "stroke": "#222222",
        "fill": "#ffffff",
        "stroke_width": 2
      }
    }
  ]
}
```

The actual schema may evolve as new capabilities are implemented. Versioning will allow future releases to handle older documents safely.

## Development Roadmap

| Version | Milestone |
|---|---|
| v0.1.0 | Project foundation |
| v0.2.0 | Infinite canvas and camera |
| v0.3.0 | Basic shapes and rendering |
| v0.4.0 | Selection and manipulation |
| v0.5.0 | Undo and redo |
| v0.6.0 | Advanced drawing tools |
| v0.7.0 | Document persistence |
| v0.8.0 | SVG and PNG export |
| v0.9.0 | UI polish and GNOME integration |
| v0.9.1-rc.1 | Release candidate |
| v1.0.0 | First stable release |

See [ROADMAP.md](ROADMAP.md) for the detailed implementation plan.

## Design Philosophy

Chalkboard should feel like a natural part of the GNOME desktop.

The application will prioritize:

- Simplicity over unnecessary features.
- Native GTK components over web-based interfaces.
- A clean workspace with minimal distractions.
- Predictable keyboard shortcuts.
- Reliable document handling.
- Maintainable code over premature optimization.

## License

To be decided.