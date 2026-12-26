# Chalkboard — Roadmap from 1.0.0 to 2.0.0

**2.0 goal: a native whiteboard that feels as fluid as tldraw.** No server, accounts or collaboration. Each phase is judged by how it feels, not by feature count.

## Build into 1.0, not later

Native feel is hard to retrofit.

- Two-finger scroll pans, pinch zooms at the pointer (`Gtk.EventControllerScroll`, `Gtk.GestureZoom`).
- Space-drag and middle-drag pan.
- Single-key tool switching; `Esc` cancels any gesture.
- One gesture is one undo step.
- Cached render nodes per shape.

## The quality bar (check every phase)

- [ ] p95 frame time under 16.7 ms while panning a 2,000-shape board.
- [ ] No visible lag between pointer and freehand stroke.
- [ ] Every common action works without opening a menu.
- [ ] Correct with mouse, touchpad, light, dark and fractional scaling.

---

## Phase 11 — Interaction Feel (v1.1.0)

- [ ] Use it daily for two weeks; compare each action side by side with tldraw.
- [x] Tune drag thresholds, hit areas and resize handles.
- [x] Animate zoom-to-fit and zoom-to-selection; respect reduced motion.
- [x] Autoscroll when dragging to an edge.
- [x] Tool lock, duplicate by Alt-drag, constrain with Shift.

**Done when:** You can draw a ten-box diagram without thinking about the tool.

## Phase 12 — Arrows and Text (v1.2.0)

- [x] Curved arrows with a bend handle.
- [x] Clear binding previews before release.
- [x] Arrow labels.
- [x] Text in shapes that wraps and grows the shape.
- [x] Double-click empty canvas to type.

**Done when:** Moving boxes in a dense diagram needs no manual arrow repair.

## Phase 13 — Freehand and Pen (v1.3.0)

- [ ] Pressure-sensitive strokes (`Gtk.GestureStylus`), tested on real hardware.
- [x] Smoothing that does not shift the line after release.
- [x] Highlighter and stroke eraser.
- [x] Simplify stored points to limit file size.

**Risk:** Python may struggle here. Profile first; move only the slow geometry to Rust if necessary.

## Phase 14 — Snapping and Organization (v1.4.0)

- [x] Alignment and spacing guides.
- [x] Align, distribute, group, lock.
- [x] Frames and sticky notes.
- [ ] Spatial index only if profiling calls for it.

## Phase 15 — GNOME Integration (v1.5.0)

- [x] Paste and drag in images and text.
- [x] Copy a selection as PNG and SVG.
- [x] File portals, recent files, open from Files.
- [x] Follow system theme.
- [x] Keyboard-only navigation and labelled controls.
- [x] Migrate to a ZIP format for images; keep opening old files.

## Phase 16 — Visual Style (v1.6.0)

- [x] A small, consistent color and stroke palette.
- [x] Floating toolbar and contextual style panel.
- [x] Optional hand-drawn style with a saved random seed.

**Trade-off:** tldraw's floating controls suit a canvas; standard Libadwaita sidebars feel more GNOME but take space. Prototype both.

## Phase 17 — Release Candidate (v2.0.0-rc.1)

- [x] Freeze features.
- [ ] Watch five people use it without help; fix where they stall.
- [x] Test every older file format.
- [x] Run the quality bar on a modest laptop.

## Phase 18 — Stable (v2.0.0)

- [x] Fix release blockers.
- [ ] Publish the Flatpak, screenshots and short demo.

---

## Not in 2.0

Collaboration, cloud sync, plugins, AI generation, mobile.
