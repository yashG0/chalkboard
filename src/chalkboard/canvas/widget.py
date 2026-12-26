# SPDX-License-Identifier: GPL-3.0-or-later
"""Custom GTK4 infinite canvas widget."""

from gi.repository import Adw, Gdk, GObject, Graphene, Gtk

from ..core.camera import Camera
from ..core.document import Document
from ..core.shape import Shape, new_shape
from ..core.style import Style
from .renderer import render_scene
from .tools import Tool

ZOOM_STEP = 1.15
SCROLL_ZOOM_BASE = 1.1
SCROLL_PAN_SCALE = 24.0


class ChalkboardCanvas(Gtk.Widget):
    """Infinite canvas supporting pan, zoom-to-cursor, grid, and shape drawing."""

    __gtype_name__ = 'ChalkboardCanvas'

    __gsignals__ = {
        'camera-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'tool-changed': (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(
        self,
        camera: Camera | None = None,
        document: Document | None = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.camera = camera if camera is not None else Camera()
        self.document = document if document is not None else Document()
        self.active_tool: Tool = Tool.RECTANGLE
        self.active_style: Style = Style()

        self._style_manager = Adw.StyleManager.get_default()
        self._style_manager.connect('notify::dark', lambda *_: self.queue_draw())

        self._pointer_x = 0.0
        self._pointer_y = 0.0
        self._space_pressed = False
        self._panning = False
        self._pan_last_x = 0.0
        self._pan_last_y = 0.0
        self._pinch_start_zoom = self.camera.zoom

        self._draft_shape: Shape | None = None
        self._drag_start_world = (0.0, 0.0)

        self.set_focusable(True)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.set_cursor_from_name('crosshair')

        self._setup_controllers()

    def _setup_controllers(self) -> None:
        motion = Gtk.EventControllerMotion.new()
        motion.connect('motion', self._on_motion)
        self.add_controller(motion)

        drag = Gtk.GestureDrag.new()
        drag.set_button(0)
        drag.connect('drag-begin', self._on_drag_begin)
        drag.connect('drag-update', self._on_drag_update)
        drag.connect('drag-end', self._on_drag_end)
        self.add_controller(drag)

        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.connect('scroll', self._on_scroll)
        self.add_controller(scroll)

        zoom_gesture = Gtk.GestureZoom.new()
        zoom_gesture.connect('begin', self._on_pinch_begin)
        zoom_gesture.connect('scale-changed', self._on_pinch_scale_changed)
        self.add_controller(zoom_gesture)

        key_controller = Gtk.EventControllerKey.new()
        key_controller.connect('key-pressed', self._on_key_pressed)
        key_controller.connect('key-released', self._on_key_released)
        self.add_controller(key_controller)

    def set_tool(self, tool: Tool) -> None:
        """Set the active drawing tool."""
        if self.active_tool != tool:
            self.active_tool = tool
            self.emit('tool-changed', tool.value)

    def set_stroke_color(self, color: str) -> None:
        self.active_style.stroke = color

    def set_fill_color(self, color: str) -> None:
        self.active_style.fill = color

    def _default_cursor(self) -> str:
        return 'crosshair'

    def _notify_camera_changed(self) -> None:
        self.emit('camera-changed')
        self.queue_draw()

    def zoom_in(self) -> None:
        ax, ay = self._zoom_anchor()
        self.camera.zoom_at(ax, ay, ZOOM_STEP)
        self._notify_camera_changed()

    def zoom_out(self) -> None:
        ax, ay = self._zoom_anchor()
        self.camera.zoom_at(ax, ay, 1.0 / ZOOM_STEP)
        self._notify_camera_changed()

    def reset_view(self) -> None:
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
        elif button == Gdk.BUTTON_PRIMARY:
            self._panning = False
            wx, wy = self.camera.screen_to_world(start_x, start_y)
            self._drag_start_world = (wx, wy)
            self._draft_shape = new_shape(
                self.active_tool.to_shape_type(),
                wx,
                wy,
                0.0,
                0.0,
                style=self.active_style,
            )
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        else:
            self._panning = False

    def _on_drag_update(self, gesture: Gtk.GestureDrag, offset_x: float, offset_y: float) -> None:
        if self._panning:
            dx = offset_x - self._pan_last_x
            dy = offset_y - self._pan_last_y
            self._pan_last_x = offset_x
            self._pan_last_y = offset_y
            self.camera.pan_screen(dx, dy)
            self._notify_camera_changed()
            return

        if self._draft_shape is not None:
            ok, start_x, start_y = gesture.get_start_point()
            if ok:
                wx, wy = self.camera.screen_to_world(start_x + offset_x, start_y + offset_y)
                sx, sy = self._drag_start_world
                self._draft_shape.width = wx - sx
                self._draft_shape.height = wy - sy
                self.queue_draw()

    def _on_drag_end(self, _gesture: Gtk.GestureDrag, _offset_x: float, _offset_y: float) -> None:
        if self._panning:
            self._panning = False
            self.set_cursor_from_name('grab' if self._space_pressed else self._default_cursor())
            return

        if self._draft_shape is not None:
            if not self._draft_shape.is_degenerate():
                self.document.add_shape(self._draft_shape)
            self._draft_shape = None
            self.queue_draw()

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

        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if ctrl:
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

        tool_keys = {
            Gdk.KEY_r: Tool.RECTANGLE,
            Gdk.KEY_o: Tool.ELLIPSE,
            Gdk.KEY_e: Tool.ELLIPSE,
            Gdk.KEY_d: Tool.DIAMOND,
            Gdk.KEY_l: Tool.LINE,
        }
        tool = tool_keys.get(keyval)
        if tool is not None:
            self.set_tool(tool)
            return True

        return False

    def _on_key_released(self, _controller, keyval: int, _keycode: int, _state: Gdk.ModifierType) -> None:
        if keyval == Gdk.KEY_space:
            self._space_pressed = False
            if not self._panning:
                self.set_cursor_from_name(self._default_cursor())

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width = self.get_width()
        height = self.get_height()
        if width <= 0 or height <= 0:
            return

        rect = Graphene.Rect()
        rect.init(0.0, 0.0, float(width), float(height))
        cr = snapshot.append_cairo(rect)
        render_scene(
            cr,
            self.camera,
            self.document.shapes,
            float(width),
            float(height),
            dark=self._style_manager.get_dark(),
            draft_shape=self._draft_shape,
        )
