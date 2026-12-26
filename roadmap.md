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

- [ ] Create a custom GTK4 canvas widget.
- [ ] Implement the camera model.
- [ ] Implement world-to-screen conversion.
- [ ] Implement screen-to-world conversion.
- [ ] Support canvas panning.
- [ ] Support zooming.
- [ ] Implement zoom towards the pointer.
- [ ] Render an adaptive background grid.
- [ ] Add minimum and maximum zoom limits.
- [ ] Write camera transformation tests.

### Expected result

A functioning infinite canvas with smooth panning and zooming.

**Git milestone:** `v0.2.0`

---

## Phase 2 — Basic Shapes and Rendering

<badge color="info">v0.3.0</badge>

**Goal:** Allow users to create and render basic objects.

### Tasks

- [ ] Define the base shape model.
- [ ] Implement rectangle shapes.
- [ ] Implement ellipse shapes.
- [ ] Implement diamond shapes.
- [ ] Implement line shapes.
- [ ] Create the canvas renderer.
- [ ] Render shapes using GTK's rendering infrastructure.
- [ ] Integrate Cairo where appropriate.
- [ ] Implement pointer-based shape creation.
- [ ] Add basic stroke and fill styling.
- [ ] Write shape and rendering-related tests.

### Expected result

Users can open Chalkboard and draw basic shapes on the infinite canvas.

**Git milestone:** `v0.3.0`

---

## Phase 3 — Selection and Manipulation

<badge color="info">v0.4.0</badge>

**Goal:** Make created objects editable.

### Tasks

- [ ] Implement shape hit testing.
- [ ] Select individual shapes.
- [ ] Support multiple selection.
- [ ] Implement marquee selection.
- [ ] Draw selection outlines.
- [ ] Add resize handles.
- [ ] Support moving shapes.
- [ ] Support resizing shapes.
- [ ] Support rotation.
- [ ] Add keyboard-based nudging.
- [ ] Add basic selection keyboard shortcuts.
- [ ] Introduce a spatial index if profiling or interaction complexity justifies it.

### Expected result

Users can select, move, resize, and manipulate objects.

**Git milestone:** `v0.4.0`

---

## Phase 4 — Undo and Redo

<badge color="info">v0.5.0</badge>

**Goal:** Make editing operations reversible.

### Tasks

- [ ] Design the command/history system.
- [ ] Implement add-shape commands.
- [ ] Implement delete-shape commands.
- [ ] Implement transform commands.
- [ ] Implement style-change commands.
- [ ] Implement reorder commands.
- [ ] Add undo support.
- [ ] Add redo support.
- [ ] Coalesce continuous operations such as dragging.
- [ ] Add copy and paste support.

### Expected result

Users can safely edit their boards and reverse previous operations.

**Git milestone:** `v0.5.0`

---

## Phase 5 — Advanced Drawing Tools

<badge color="info">v0.6.0</badge>

**Goal:** Expand Chalkboard beyond basic geometric shapes.

### Tasks

- [ ] Implement arrow drawing.
- [ ] Support arrow endpoints.
- [ ] Add freehand drawing.
- [ ] Implement freehand stroke smoothing.
- [ ] Add eraser functionality.
- [ ] Implement text objects.
- [ ] Add inline text editing.
- [ ] Integrate Pango text rendering.
- [ ] Implement shape-to-shape arrow bindings.
- [ ] Add stroke styles.
- [ ] Add opacity controls.
- [ ] Implement layer ordering.
- [ ] Improve drawing interaction feedback.

### Expected result

Users can create diagrams, annotations, and freeform sketches.

**Git milestone:** `v0.6.0`

---

## Phase 6 — Document Persistence

<badge color="info">v0.7.0</badge>

**Goal:** Make boards persistent and reliable.

### Tasks

- [ ] Finalize the JSON document structure.
- [ ] Implement serialization.
- [ ] Implement deserialization.
- [ ] Add schema versioning.
- [ ] Implement new document creation.
- [ ] Implement opening documents.
- [ ] Implement saving documents.
- [ ] Implement Save As.
- [ ] Track unsaved changes.
- [ ] Add save confirmation when necessary.
- [ ] Implement automatic recovery.
- [ ] Handle malformed or unsupported documents.
- [ ] Add persistence tests.

### Expected result

Users can save boards, close the application, and reopen their work reliably.

**Git milestone:** `v0.7.0`

---

## Phase 7 — Export

<badge color="info">v0.8.0</badge>

**Goal:** Allow users to use their boards outside Chalkboard.

### Tasks

- [ ] Implement SVG export.
- [ ] Implement PNG export.
- [ ] Support multiple PNG scales (1x, 2x, 3x).
- [ ] Support transparent backgrounds.
- [ ] Add export dialogs.
- [ ] Add clipboard support.
- [ ] Test exported documents with external viewers.

### Expected result

Users can export their boards as SVG and PNG files.

**Git milestone:** `v0.8.0`

---

## Phase 8 — UI Polish and GNOME Integration

<badge color="info">v0.9.0</badge>

**Goal:** Make the application feel complete and consistent with GNOME.

### Tasks

- [ ] Design the main toolbar.
- [ ] Implement the properties inspector.
- [ ] Add zoom controls.
- [ ] Improve tool selection feedback.
- [ ] Add keyboard shortcut handling.
- [ ] Improve dialogs and menus.
- [ ] Support light and dark themes.
- [ ] Improve application icons and metadata.
- [ ] Test Wayland behaviour.
- [ ] Test fractional scaling.
- [ ] Profile rendering and interaction performance.
- [ ] Fix performance bottlenecks based on profiling.
- [ ] Improve error handling and user feedback.

### Expected result

A polished native GNOME application with consistent UI behaviour.

**Git milestone:** `v0.9.0`

---

## Phase 9 — Release Candidate

<badge color="info">v0.9.1-rc.1</badge>

**Goal:** Prepare Chalkboard for stable release.

### Tasks

- [ ] Review all implemented features.
- [ ] Run the complete test suite.
- [ ] Fix release-blocking bugs.
- [ ] Build the Flatpak package.
- [ ] Test Flatpak installation.
- [ ] Verify file access and portal integration.
- [ ] Test clean installation.
- [ ] Update README.
- [ ] Write user documentation.
- [ ] Prepare screenshots.
- [ ] Document known limitations.
- [ ] Prepare release notes.

### Expected result

A release candidate ready for wider testing.

**Git milestone:** `v0.9.1-rc.1`

---

## Phase 10 — Stable Release

<badge color="success">v1.0.0</badge>

**Goal:** Publish the first stable version of Chalkboard.

### Tasks

- [ ] Complete release testing.
- [ ] Fix critical bugs.
- [ ] Freeze new features.
- [ ] Verify document compatibility.
- [ ] Build the final Flatpak.
- [ ] Perform a clean installation test.
- [ ] Finalize documentation.
- [ ] Prepare release notes.
- [ ] Create the Git tag.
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
