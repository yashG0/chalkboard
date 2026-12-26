# Chalkboard — Roadmap from 1.0.0 to 2.0.0

**2.0 theme: real-time collaboration.** A major version should mean one large change in what the app is. 1.x makes it a better solo whiteboard and prepares the core. 2.0 lets people share a board.

This is a direction, not a contract. Revise it after 1.0 based on what you and other users actually hit.

Anything deferred from 1.0 (rotation, diamond, layers, SVG export, sketchy style) goes into 1.1 or 1.2.

## Do these before 1.0

They are cheap now and expensive later.

- Give every shape and binding a UUID, not `shape-001`.
- Route every document mutation through one `apply(changes)` function. No tool edits shapes directly.
- Store z-order as a sortable key per shape (fractional indexing), not array position.
- Keep camera, selection and active tool out of shared document data.

---

## Phase 11 — Daily-Use Fixes (v1.1.0)

**Goal:** Remove the friction found by using 1.0.

- [ ] Use Chalkboard for your own diagrams for two weeks and log every annoyance.
- [ ] Fix the ten worst.
- [ ] Add a shortcut list, duplicate, and style memory per tool.
- [ ] Add opt-in logging and a way to report bugs.

**Done when:** You no longer switch to another tool for a normal diagram.

## Phase 12 — Organization (v1.2.0)

**Goal:** Make large diagrams manageable.

- [ ] Snapping and alignment guides.
- [ ] Align and distribute.
- [ ] Grouping, locking, frames.
- [ ] Elbow arrows (start with simple routing, no obstacle avoidance).

**Trade-off:** Nested groups and frames complicate hit testing, transforms and undo. Allow one level first if the design gets messy.

**Done when:** A 100-shape architecture diagram can be rearranged without fixing arrows by hand.

## Phase 13 — Images and File Container (v1.3.0)

**Goal:** Paste screenshots into boards.

- [ ] Paste and drag-and-drop images.
- [ ] Move to a ZIP container: `document.json` plus `assets/`.
- [ ] Name assets by content hash to avoid duplicates.
- [ ] Open all older JSON files and migrate on save.
- [ ] Limit image and archive sizes; reject unsafe paths.

**Why not base64 in JSON:** It inflates files by about a third and rewrites every image on each autosave.

**Done when:** Every fixture from 1.0–1.2 opens without loss.

## Phase 14 — Interoperability (v1.4.0)

- [ ] PDF export.
- [ ] Excalidraw import (document what is lost).
- [ ] Command-line export: `chalkboard export board.chalk --svg`.
- [ ] Search text across a board.

**Done when:** A board can be exported in a script without opening the window.

## Phase 15 — Scale and Performance (v1.5.0)

**Goal:** Know your limits before adding networking.

- [ ] Write a repeatable benchmark: 5,000 shapes and 500 long strokes.
- [ ] Profile pan, zoom, selection, load and save.
- [ ] Cull off-screen shapes.
- [ ] Add a spatial index only if profiles show hit testing or culling is slow.
- [ ] Move slow saving or export off the UI thread.

**Target:** p95 frame time under 16.7 ms while panning, on your own machine.

## Phase 16 — Sync-Ready Core (v1.6.0)

**Goal:** Make changes serializable. No networking yet.

- [ ] Represent edits as create, update and delete records.
- [ ] Separate local undo history from the document change stream.
- [ ] Undo only your own changes, even when others have edited since.
- [ ] Decide conflict handling with two small spikes:
  - **Server-ordered, last write wins per property:** simpler, needs a server, can lose concurrent text edits.
  - **CRDT (for example `pycrdt`):** better offline merging, more complexity and a new data model.
- [ ] Write tests that apply changes from two simulated clients in different orders.

**Done when:** Both clients always converge, including delete-versus-move and arrows bound to deleted shapes.

## Phase 17 — Sync Server Alpha (v1.7.0)

- [ ] WebSocket server with rooms, behind an experimental setting.
- [ ] Snapshot plus change log persisted in PostgreSQL.
- [ ] Client sends changes, server validates and orders them.
- [ ] Network work off the GTK thread; apply results with `GLib.idle_add`.
- [ ] Add network permission to the Flatpak manifest.

**Choice:** A Python server can share validation code with the client. A Go server is better concurrency practice but duplicates the document rules.

**Done when:** Two app instances edit one board over a real network.

## Phase 18 — Presence and Offline (v1.8.0)

- [ ] Live cursors and selections (never saved).
- [ ] Reconnect and resend unacknowledged changes.
- [ ] Make resends idempotent with change IDs.
- [ ] Keep a local copy and show clear sync status.

**Done when:** Disconnecting, editing on both sides and reconnecting loses nothing without telling the user.

## Phase 19 — Security and Operations (v1.9.0)

- [ ] TLS, room tokens with revocation, view-only links.
- [ ] Message size limits and rate limits.
- [ ] Server backups and a tested restore.
- [ ] Protocol version check between old clients and new servers.
- [ ] Docker-based self-hosting guide.

**Done when:** A stranger cannot read or damage a board, and you have restored one from backup.

## Phase 20 — Release Candidate (v2.0.0-rc.1)

- [ ] Freeze features.
- [ ] Load test 20 users in one room.
- [ ] Fault test: kill the server, drop packets, sleep the laptop.
- [ ] Test upgrades from every 1.x file format.
- [ ] Run a beta with at least five real users.

## Phase 21 — Stable Release (v2.0.0)

- [ ] Fix release blockers.
- [ ] Publish Flatpak, server image and release notes.
- [ ] Document protocol, limits and privacy behavior.

**Done when:** Solo use still works fully offline with no account and no server.

---

## Not in 2.0

Mobile app, plugin system, AI generation, video or voice chat, and a paid hosted service. Each would be a project of its own.
