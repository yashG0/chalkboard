# Chalkboard v2.7.0 — Manual Cross-Platform Verification Checklist

Automated CI results do **not** count toward these checks. A row in `PARITY.md` can only be marked `Pass` after being physically verified on that OS.

Repeat every item on **Linux**, **Windows**, and **macOS**:

## 1. Trackpad, Scroll & Gestures
- [ ] Two-finger scroll pans smoothly in all directions.
- [ ] Pinch-to-zoom anchors under the pointer/fingers smoothly (no jumps or stalls).
- [ ] Modifier + wheel zoom works (`Ctrl` + wheel on Linux/Windows, `⌘` + wheel on macOS).
- [ ] Space + drag and middle-mouse drag pan cleanly.

## 2. Stylus / Drawing Tablet Hardware
- [ ] Freehand pen (`P`) varies stroke width smoothly with stylus pressure (`Gtk.GestureStylus`).
- [ ] Lifting stylus resets pressure cleanly and does not connect to the next stroke.
- [ ] No phantom click-shift or accidental line snap when tapping shapes with a stylus.

## 3. Clipboard Interop with External Apps
- [ ] **Copy as PNG** pastes cleanly into an external app (e.g., browser, Discord/Slack, Preview/Paint, LibreOffice).
- [ ] **Copy Selection as PNG** pastes with transparent background.
- [ ] **Copy Selection as SVG** pastes valid SVG text into a text editor / vector editor.
- [ ] Copying an image from a browser/screenshot tool and pressing `Ctrl+V` / `⌘V` inserts it onto the canvas.
- [ ] Copying plain text from another app and pasting creates a text shape on the canvas.

## 4. HiDPI & Display Scaling
- [ ] Canvas, shapes, arrows, icons, and text render razor-sharp at `1×`, `1.5×`/`1.25×` fractional, and `2×` HiDPI scaling.
- [ ] Inline text editor aligns pixel-for-pixel over shapes at both `100%` and `200%` zoom.
- [ ] Style Inspector drag tracks the cursor smoothly with no oscillation and keeps identical collapsed/expanded width.

## 5. Fonts & Devanagari / IME Input
- [ ] New text defaults to **`Draw`** (`Shantell Sans Informal` — handwritten, **not** system Sans fallback).
- [ ] Typing **Devanagari / Hindi** (e.g., `नमस्ते चॉकबोर्ड`) with the OS input method works live inside rectangles, ellipses, diamonds, cylinders, sticky notes, and standalone text.
- [ ] Exported PNG and SVG preserve both `Draw` font and Devanagari shaping accurately.

## 6. OS-Native Integration & Crash Recovery
- [ ] Modifier keys feel native (`⌘` on macOS in menus, tooltips, Shortcuts dialog, and keyboard; `Ctrl` on Linux/Windows).
- [ ] Window controls (close/min/max, traffic lights on macOS, titlebar on Windows) behave natively.
- [ ] Dragging an image file from Files / Explorer / Finder onto the canvas embeds it.
- [ ] Opening `tests/fixtures/cross_os_sample.chalk` saved on another OS shows all 4 shapes, Devanagari label, arrow, and embedded PNG asset.
- [ ] Double-clicking a `.chalk` file launches Chalkboard and opens the board.
- [ ] **Real crash-recovery test:** Draw a shape (+ drop an image), wait **35 seconds**, force-kill the app (`pkill -9` on Linux/macOS, Task Manager End Task on Windows), reopen, verify **"Recover Unsaved Board?"** appears, click **Recover**, and confirm shape + image return intact.
- [ ] Verify data/config location:
  - Linux: `$XDG_DATA_HOME/chalkboard/` & `$XDG_CONFIG_HOME/chalkboard/`
  - Windows: `%APPDATA%\Chalkboard\`
  - macOS: `~/Library/Application Support/Chalkboard/`
- [ ] Disconnect from internet and confirm launching, drawing, `Draw` font, saving, and PNG/SVG export all work 100% offline.
