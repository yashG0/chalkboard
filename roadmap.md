# Chalkboard — Development Roadmap

This document describes the planned development of Chalkboard, from the initial project foundation to its first stable release.

The roadmap is divided into milestones. Each milestone should result in a usable improvement to the application.

## Technology Stack

- Python
- GTK4
- Libadwaita
- GSK / GtkSnapshot
- Cairo
- Pango
- Meson
- Flatpak

The core logic should remain GTK-independent wherever practical.

---

## Phase 0 — Project Foundation

<badge color="info">v0.1.0</badge>

**Goal:** Establish the application structure and get a basic native GNOME window running.

### Tasks

- [x] Create the Python project.
- [x] Establish the initial directory structure.
- [x] Configure Meson.
- [x] Set up GTK4 and Libadwaita.
- [x] Create an AdwApplication.
- [x] Create the main application window.
- [x] Add application metadata and desktop entry.
- [x] Configure application resources and icons.
- [x] Set up basic tests.
- [x] Add initial README and development documentation.

### Expected result

A working native Chalkboard application that launches successfully on GNOME.

**Git milestone:** `v0.1.0`

---

## Phase 1 — Infinite Canvas and Camera

<badge color="info">v0.2.0</badge>

**Goal:** Implement the foundation of the whiteboard workspace.

### Tasks

- [x] Create a custom GTK4 canvas widget.
- [x] Implement the camera model.
- [x] Implement world-to-screen conversion.
- [x] Implement screen-to-world conversion.
- [x] Support canvas panning.
- [x] Support zooming.
- [x] Implement zoom towards the pointer.
- [x] Render an adaptive background grid.
- [x] Add minimum and maximum zoom limits.
- [x] Write camera transformation tests.

### Expected result

A functioning infinite canvas with smooth panning and zooming.

**Git milestone:** `v0.2.0`

---

## Phase 2 — Basic Shapes and Rendering

<badge color="info">v0.3.0</badge>

**Goal:** Allow users to create and render basic objects.

### Tasks

- [x] Define the base shape model.
- [x] Implement rectangle shapes.
- [x] Implement ellipse shapes.
- [x] Implement diamond shapes.
- [x] Implement line shapes.
- [x] Create the canvas renderer.
- [x] Render shapes using GTK's rendering infrastructure.
- [x] Integrate Cairo where appropriate.
- [x] Implement pointer-based shape creation.
- [x] Add basic stroke and fill styling.
- [x] Write shape and rendering-related tests.

### Expected result

Users can open Chalkboard and draw basic shapes on the infinite canvas.

**Git milestone:** `v0.3.0`

---

## Phase 3 — Selection and Manipulation

<badge color="info">v0.4.0</badge>

**Goal:** Make created objects editable.

### Tasks

- [x] Implement shape hit testing.
- [x] Select individual shapes.
- [x] Support multiple selection.
- [x] Implement marquee selection.
- [x] Draw selection outlines.
- [x] Add resize handles.
- [x] Support moving shapes.
- [x] Support resizing shapes.
- [x] Support rotation.
- [x] Add keyboard-based nudging.
- [x] Add basic selection keyboard shortcuts.
- [ ] Introduce a spatial index if profiling or interaction complexity justifies it.

### Expected result

Users can select, move, resize, and manipulate objects.

**Git milestone:** `v0.4.0`

---

## Phase 4 — Undo and Redo

<badge color="info">v0.5.0</badge>

**Goal:** Make editing operations reversible.

### Tasks

- [x] Design the command/history system.
- [x] Implement add-shape commands.
- [x] Implement delete-shape commands.
- [x] Implement transform commands.
- [x] Implement style-change commands.
- [x] Implement reorder commands.
- [x] Add undo support.
- [x] Add redo support.
- [x] Coalesce continuous operations such as dragging.
- [x] Add copy and paste support.

### Expected result

Users can safely edit their boards and reverse previous operations.

**Git milestone:** `v0.5.0`

---

## Phase 5 — Advanced Drawing Tools

<badge color="info">v0.6.0</badge>

**Goal:** Expand Chalkboard beyond basic geometric shapes.

### Tasks

- [x] Implement arrow drawing.
- [x] Support arrow endpoints.
- [x] Add freehand drawing.
- [x] Implement freehand stroke smoothing.
- [x] Add eraser functionality.
- [x] Implement text objects.
- [x] Add inline text editing.
- [x] Integrate Pango text rendering.
- [x] Implement shape-to-shape arrow bindings.
- [x] Add stroke styles.
- [x] Add opacity controls.
- [x] Implement layer ordering.
- [x] Improve drawing interaction feedback.

### Expected result

Users can create diagrams, annotations, and freeform sketches.

**Git milestone:** `v0.6.0`

---

## Phase 6 — Document Persistence

<badge color="info">v0.7.0</badge>

**Goal:** Make boards persistent and reliable.

### Tasks

- [x] Finalize the JSON document structure.
- [x] Implement serialization.
- [x] Implement deserialization.
- [x] Add schema versioning.
- [x] Implement new document creation.
- [x] Implement opening documents.
- [x] Implement saving documents.
- [x] Implement Save As.
- [x] Track unsaved changes.
- [x] Add save confirmation when necessary.
- [x] Implement automatic recovery.
- [x] Handle malformed or unsupported documents.
- [x] Add persistence tests.

### Expected result

Users can save boards, close the application, and reopen their work reliably.

**Git milestone:** `v0.7.0`

---

## Phase 7 — Export

<badge color="info">v0.8.0</badge>

**Goal:** Allow users to use their boards outside Chalkboard.

### Tasks

- [x] Implement SVG export.
- [x] Implement PNG export.
- [x] Support multiple PNG scales (1x, 2x, 3x).
- [x] Support transparent backgrounds.
- [x] Add export dialogs.
- [x] Add clipboard support.
- [x] Test exported documents with external viewers.

### Expected result

Users can export their boards as SVG and PNG files.

**Git milestone:** `v0.8.0`

---

## Phase 8 — UI Polish and GNOME Integration

<badge color="info">v0.9.0</badge>

**Goal:** Make the application feel complete and consistent with GNOME.

### Tasks

- [x] Design the main toolbar.
- [x] Implement the properties inspector.
- [x] Add zoom controls.
- [x] Improve tool selection feedback.
- [x] Add keyboard shortcut handling.
- [x] Improve dialogs and menus.
- [x] Support light and dark themes.
- [x] Improve application icons and metadata.
- [x] Test Wayland behaviour.
- [x] Test fractional scaling.
- [ ] Profile rendering and interaction performance.
- [ ] Fix performance bottlenecks based on profiling.
- [x] Improve error handling and user feedback.

### Expected result

A polished native GNOME application with consistent UI behaviour.

**Git milestone:** `v0.9.0`

---

## Phase 9 — Release Candidate

<badge color="info">v0.9.1-rc.1</badge>

**Goal:** Prepare Chalkboard for stable release.

### Tasks

- [x] Review all implemented features.
- [x] Run the complete test suite.
- [x] Fix release-blocking bugs.
- [x] Build the Flatpak package.
- [x] Test Flatpak installation.
- [x] Verify file access and portal integration.
- [x] Test clean installation.
- [x] Update README.
- [x] Write user documentation.
- [ ] Prepare screenshots.
- [x] Document known limitations.
- [x] Prepare release notes.

### Expected result

A release candidate ready for wider testing.

**Git milestone:** `v0.9.1-rc.1`

---

## Phase 10 — Stable Release

<badge color="success">v1.0.0</badge>

**Goal:** Publish the first stable version of Chalkboard.

### Tasks

- [x] Complete release testing.
- [x] Fix critical bugs.
- [x] Freeze new features.
- [x] Verify document compatibility.
- [x] Build the final Flatpak.
- [x] Perform a clean installation test.
- [x] Finalize documentation.
- [x] Prepare release notes.
- [x] Create the Git tag.
- [ ] Publish the release artifacts.
- [ ] Prepare a Flathub submission.

### Expected result

Chalkboard 1.0.0 is ready for everyday use.

**Git milestone:** `v1.0.0`

---

## What 1.0.0 Should Include

The first stable release should provide:

- Native GTK4 and Libadwaita application.
- Infinite canvas with pan and zoom.
- Adaptive grid.
- Basic geometric shapes.
- Arrows and freehand drawing.
- Text annotations.
- Selection and manipulation.
- Undo and redo.
- Styling and layer ordering.
- JSON-based document persistence.
- Automatic recovery.
- SVG and PNG export.
- Clipboard support.
- Keyboard shortcuts.
- Light and dark theme support.
- Flatpak distribution.

## Features Outside the Initial 1.0 Scope

These features can be considered after the first stable release:

- Real-time collaboration.
- Cloud synchronization.
- Advanced automatic layout.
- Image editing.
- Plugin ecosystem.
- AI diagram generation.
- Mobile application.

The goal is to deliver a reliable whiteboard first, rather than expanding the feature set too early.

---

## Development Principles

1. **Build incrementally:** Complete one milestone before moving to the next.
2. **Test the core:** Geometry, camera transformations, document operations, and history should have automated tests.
3. **Keep the core independent:** Avoid coupling application logic to GTK wherever practical.
4. **Profile before optimizing:** Do not introduce complex data structures or native extensions without evidence that they are needed.
5. **Protect user documents:** Saving, loading, and recovery must be reliable.
6. **Commit regularly:** Use meaningful Git commits after completing individual tasks.
7. **Avoid scope creep:** Keep the 1.0 release focused.

## First Development Target

Do not think about the entire 1.0 release yet.

The first meaningful target is **v0.3.0**:

A native Chalkboard window with an infinite canvas where you can pan, zoom, and draw basic shapes.

Once that works reliably, build the rest on top of it.
