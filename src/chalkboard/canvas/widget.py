# SPDX-License-Identifier: GPL-3.0-or-later
"""Custom GTK4 infinite canvas widget."""

from gi.repository import Adw, Gdk, GObject, Graphene, Gtk

from ..core.camera import Camera
from .grid import draw_grid

ZOOM_STEP = 1.15
SCROLL_ZOOM_BASE = 1.1
SCROLL_PAN_SCALE = 24.0


class ChalkboardCanvas(Gtk.Widget):
    """Infinite canvas supporting smooth pan, zoom-to-cursor, and adaptive grid."""

    __gtype_name__ = 'ChalkboardCanvas'

    __gsignals__ = {
        'camera-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, camera: Camera | None = None, **kwargs):
        super().__init__(**kwargs)
        self.camera = camera if camera is not None else Camera()
        self._style_manager = Adw.StyleManager.get_default()
        self._style_manager.connect('notify::dark', lambda *_: self.queue_draw())

        self._pointer_x = 0.0
        self._pointer_y = 0.0
        self._space_pressed = False
        self._panning = False
        self._pan_last_x = 0.0
        self._pan_last_y = 0.0
        self._pinch_start_zoom = self.camera.zoom

        self.set_focusable(True)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_overflow(Gtk.Overflow.HIDDEN)

        self._setup_controllers()

    def _setup_controllers(self) -> None:
        # Track pointer position for keyboard / scroll zoom anchoring
        motion = Gtk.EventControllerMotion.new()
        motion.connect('motion', self._on_motion)
        self.add_controller(motion)

        # Drag controller for middle-button pan and Space+left-button pan
        drag = Gtk.GestureDrag.new()
        drag.set_button(0)  # inspect button in drag-begin
        drag.connect('drag-begin', self._on_drag_begin)
        drag.connect('drag-update', self._on_drag_update)
        drag.connect('drag-end', self._on_drag_end)
        self.add_controller(drag)

        # Scroll controller: pan normally, Ctrl+scroll zooms toward pointer
        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.connect('scroll', self._on_scroll)
        self.add_controller(scroll)

        # Trackpad pinch-to-zoom
        zoom_gesture = Gtk.GestureZoom.new()
        zoom_gesture.connect('begin', self._on_pinch_begin)
        zoom_gesture.connect('scale-changed', self._on_pinch_scale_changed)
        self.add_controller(zoom_gesture)

        # Keyboard shortcuts for pan mode (Space) and zoom
        key_controller = Gtk.EventControllerKey.new()
        key_controller.connect('key-pressed', self._on_key_pressed)
        key_controller.connect('key-released', self._on_key_released)
        self.add_controller(key_controller)

    def _notify_camera_changed(self) -> None:
        self.emit('camera-changed')
        self.queue_draw()

    def zoom_in(self) -> None:
        """Zoom in anchored at the current pointer (or viewport center)."""
        ax, ay = self._zoom_anchor()
        self.camera.zoom_at(ax, ay, ZOOM_STEP)
        self._notify_camera_changed()

    def zoom_out(self) -> None:
        """Zoom out anchored at the current pointer (or viewport center)."""
        ax, ay = self._zoom_anchor()
        self.camera.zoom_at(ax, ay, 1.0 / ZOOM_STEP)
        self._notify_camera_changed()

    def reset_view(self) -> None:
        """Reset camera zoom to 100% and center the origin in the viewport."""
        self.camera.reset()
        width = self.get_width()
        height = self.get_height()
        if width > 0 and height > 0:
            self.camera.center_on(0.0, 0.0, width, height)
        self._notify_camera_changed()

    def _zoom_anchor(self) -> tuple[float, float]:
        width = self.get_width()
        height = self.get_height()
        if 0.0 < self._pointer_x < width and 0.0 < self._pointer_y < height:
            return (self._pointer_x, self._pointer_y)
        return (width / 2.0, height / 2.0)

    def _on_motion(self, _controller, x: float, y: float) -> None:
        self._pointer_x = x
        self._pointer_y = y

    def _on_drag_begin(self, gesture: Gtk.GestureDrag, start_x: float, start_y: float) -> None:
        self.grab_focus()
        button = gesture.get_current_button()
        if button == Gdk.BUTTON_MIDDLE or (button == Gdk.BUTTON_PRIMARY and self._space_pressed):
            self._panning = True
            self._pan_last_x = 0.0
            self._pan_last_y = 0.0
            self.set_cursor_from_name('grabbing')
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        else:
            self._panning = False

    def _on_drag_update(self, _gesture: Gtk.GestureDrag, offset_x: float, offset_y: float) -> None:
        if not self._panning:
            return
        dx = offset_x - self._pan_last_x
        dy = offset_y - self._pan_last_y
        self._pan_last_x = offset_x
        self._pan_last_y = offset_y
        self.camera.pan_screen(dx, dy)
        self._notify_camera_changed()

    def _on_drag_end(self, _gesture: Gtk.GestureDrag, _offset_x: float, _offset_y: float) -> None:
        if self._panning:
            self._panning = False
            self.set_cursor_from_name('grab' if self._space_pressed else None)

    def _on_scroll(self, controller: Gtk.EventControllerScroll, dx: float, dy: float) -> bool:
        state = controller.get_current_event_state()
        if state & Gdk.ModifierType.CONTROL_MASK:
            factor = SCROLL_ZOOM_BASE ** (-dy)
            self.camera.zoom_at(self._pointer_x, self._pointer_y, factor)
        else:
            self.camera.pan_screen(-dx * SCROLL_PAN_SCALE, -dy * SCROLL_PAN_SCALE)
        self._notify_camera_changed()
        return True

    def _on_pinch_begin(self, _gesture: Gtk.GestureZoom, _sequence) -> None:
        self._pinch_start_zoom = self.camera.zoom

    def _on_pinch_scale_changed(self, gesture: Gtk.GestureZoom, scale: float) -> None:
        has_center, cx, cy = gesture.get_bounding_box_center()
        if not has_center:
            cx, cy = self._zoom_anchor()
        self.camera.set_zoom_at(cx, cy, self._pinch_start_zoom * scale)
        self._notify_camera_changed()

    def _on_key_pressed(self, _controller, keyval: int, _keycode: int, state: Gdk.ModifierType) -> bool:
        if keyval == Gdk.KEY_space and not self._space_pressed:
            self._space_pressed = True
            if not self._panning:
                self.set_cursor_from_name('grab')
            return True

        if state & Gdk.ModifierType.CONTROL_MASK:
            if keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
                self.zoom_in()
                return True
            if keyval in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
                self.zoom_out()
                return True
            if keyval in (Gdk.KEY_0, Gdk.KEY_KP_0):
                self.reset_view()
                return True

        return False

    def _on_key_released(self, _controller, keyval: int, _keycode: int, _state: Gdk.ModifierType) -> None:
        if keyval == Gdk.KEY_space:
            self._space_pressed = False
            if not self._panning:
                self.set_cursor_from_name(None)

    def do_size_allocate(self, width: int, height: int, baseline: int) -> None:
        super().do_size_allocate(width, height, baseline)

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width = self.get_width()
        height = self.get_height()
        if width <= 0 or height <= 0:
            return

        rect = Graphene.Rect()
        rect.init(0.0, 0.0, float(width), float(height))
        cr = snapshot.append_cairo(rect)
        draw_grid(
            cr,
            self.camera,
            float(width),
            float(height),
            dark=self._style_manager.get_dark(),
        )
