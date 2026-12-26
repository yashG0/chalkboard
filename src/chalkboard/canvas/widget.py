# SPDX-License-Identifier: GPL-3.0-or-later
"""Custom GTK4 infinite canvas widget."""

import math

from gi.repository import Adw, Gdk, GObject, Graphene, Gtk

from ..core.camera import Camera
from ..core.document import Document
from ..core.freehand import simplify_points
from ..core.geometry import (
    apply_resize_to_bounds,
    normalize_rect,
    rotate_point,
    set_shape_bounds,
    shape_center,
)
from ..core.history import (
    AddShapesCommand,
    DeleteShapesCommand,
    History,
    ReorderShapesCommand,
    ShapeTransform,
    TransformShapesCommand,
    UpdateTextCommand,
)
from ..core.hit_test import (
    ROTATE_HANDLE,
    hit_test_handle,
    hit_test_shapes,
    shapes_in_marquee,
)
from ..core.shape import Shape, ShapeType, new_shape
from ..core.style import Style
from .renderer import render_scene
from .tools import Tool

ZOOM_STEP = 1.15
SCROLL_ZOOM_BASE = 1.1
SCROLL_PAN_SCALE = 24.0
HIT_TOLERANCE_PX = 7.0
NUDGE_STEP = 1.0
NUDGE_STEP_LARGE = 10.0
PASTE_OFFSET = 20.0

_HANDLE_CURSORS = {
    'nw': 'nwse-resize',
    'se': 'nwse-resize',
    'ne': 'nesw-resize',
    'sw': 'nesw-resize',
    'n': 'ns-resize',
    's': 'ns-resize',
    'e': 'ew-resize',
    'w': 'ew-resize',
    ROTATE_HANDLE: 'grab',
}


def estimate_text_size(text: str, font_size: float) -> tuple[float, float]:
    """Estimate a reasonable bounding box for a text shape."""
    lines = text.splitlines() or [text]
    max_len = max((len(line) for line in lines), default=1)
    width = max(24.0, max_len * font_size * 0.6)
    height = max(font_size * 1.4, len(lines) * font_size * 1.35)
    return (width, height)


class ChalkboardCanvas(Gtk.Widget):
    """Infinite canvas with pan, zoom, drawing tools, manipulation, and history."""

    __gtype_name__ = 'ChalkboardCanvas'

    __gsignals__ = {
        'camera-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'tool-changed': (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        'selection-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'history-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'text-edit-requested': (GObject.SignalFlags.RUN_FIRST, None, (str, float, float)),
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
        self.history = History()
        self.active_tool: Tool = Tool.SELECT
        self.active_style: Style = Style()
        self.selected_ids: set[str] = set()
        self._clipboard: list[Shape] = []
        self._paste_count = 0

        self._style_manager = Adw.StyleManager.get_default()
        self._style_manager.connect('notify::dark', lambda *_: self.queue_draw())

        self._pointer_x = 0.0
        self._pointer_y = 0.0
        self._space_pressed = False
        self._pinch_start_zoom = self.camera.zoom

        self._interaction: str | None = None
        self._pan_last_x = 0.0
        self._pan_last_y = 0.0
        self._drag_start_world = (0.0, 0.0)
        self._draft_shape: Shape | None = None
        self._marquee_rect: tuple[float, float, float, float] | None = None
        self._marquee_base_selection: set[str] = set()
        self._move_origins: dict[str, tuple[float, float]] = {}
        self._transform_before: dict[str, ShapeTransform] = {}
        self._resize_handle: str | None = None
        self._resize_shape_id: str | None = None
        self._resize_start_bounds = (0.0, 0.0, 0.0, 0.0)
        self._rotate_shape_id: str | None = None
        self._rotate_center = (0.0, 0.0)
        self._rotate_start_angle = 0.0
        self._rotate_initial_rotation = 0.0
        self._erased_ids: list[str] = []

        self.set_focusable(True)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.set_cursor_from_name(self._default_cursor())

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

    def _default_cursor(self) -> str:
        if self.active_tool == Tool.TEXT:
            return 'text'
        if self.active_tool == Tool.ERASER:
            return 'not-allowed'
        if self.active_tool.is_shape_tool:
            return 'crosshair'
        return 'default'

    def _selected_shapes(self) -> list[Shape]:
        return [s for s in self.document.shapes if s.id in self.selected_ids]

    def _notify_selection_changed(self) -> None:
        self.emit('selection-changed')
        self.queue_draw()

    def _notify_camera_changed(self) -> None:
        self.emit('camera-changed')
        self.queue_draw()

    def _notify_history_changed(self) -> None:
        self.emit('history-changed')

    def _prune_selection(self) -> None:
        valid = {s.id for s in self.document.shapes}
        if not self.selected_ids.issubset(valid):
            self.selected_ids &= valid
            self.emit('selection-changed')

    def set_tool(self, tool: Tool) -> None:
        if self.active_tool != tool:
            self.active_tool = tool
            if not self._space_pressed and self._interaction is None:
                self.set_cursor_from_name(self._default_cursor())
            self.emit('tool-changed', tool.value)

    def commit_text(
        self,
        shape_id: str,
        world_x: float,
        world_y: float,
        text: str,
    ) -> bool:
        """Create or update a text shape from inline editor input.

        Returns ``True`` if the document was modified.
        """
        text = text.strip()
        if shape_id:
            existing = self.document.get_shape(shape_id)
            if existing is None:
                return False
            if not text:
                self.history.execute(DeleteShapesCommand(self.document, [shape_id]), self.document)
                self.selected_ids.discard(shape_id)
                self._notify_history_changed()
                self._notify_selection_changed()
                return True
            if text == existing.text:
                return False
            w, h = estimate_text_size(text, existing.font_size)
            before = (existing.text, existing.width, existing.height)
            after = (text, w, h)
            self.history.execute(UpdateTextCommand(shape_id, before, after), self.document)
            self._notify_history_changed()
            self.queue_draw()
            return True

        if not text:
            return False
        font_size = 18.0
        w, h = estimate_text_size(text, font_size)
        shape = new_shape(
            ShapeType.TEXT,
            world_x,
            world_y,
            w,
            h,
            style=self.active_style,
            text=text,
            font_size=font_size,
        )
        self.history.execute(AddShapesCommand([shape]), self.document)
        self.selected_ids = {shape.id}
        self._notify_history_changed()
        self._notify_selection_changed()
        return True

    def _reorder_selected(self, mode: str) -> None:
        if not self.selected_ids:
            return
        before = self.document.shape_order()
        if mode == 'front':
            after = self.document.order_bring_to_front(self.selected_ids)
        elif mode == 'back':
            after = self.document.order_send_to_back(self.selected_ids)
        elif mode == 'forward':
            after = self.document.order_bring_forward(self.selected_ids)
        else:
            after = self.document.order_send_backward(self.selected_ids)
        if after != before:
            self.history.execute(ReorderShapesCommand(before, after), self.document)
            self._notify_history_changed()
            self.queue_draw()

    def undo(self) -> bool:
        if self.history.undo(self.document):
            self.document.update_bindings()
            self._prune_selection()
            self._notify_history_changed()
            self.queue_draw()
            return True
        return False

    def redo(self) -> bool:
        if self.history.redo(self.document):
            self.document.update_bindings()
            self._prune_selection()
            self._notify_history_changed()
            self.queue_draw()
            return True
        return False

    def select_all(self) -> None:
        self.selected_ids = {s.id for s in self.document.shapes}
        self._notify_selection_changed()

    def clear_selection(self) -> None:
        if self.selected_ids:
            self.selected_ids.clear()
            self._notify_selection_changed()

    def delete_selected(self) -> None:
        if not self.selected_ids:
            return
        cmd = DeleteShapesCommand(self.document, list(self.selected_ids))
        self.history.execute(cmd, self.document)
        self.document.update_bindings()
        self.selected_ids.clear()
        self._notify_history_changed()
        self._notify_selection_changed()

    def copy_selected(self) -> None:
        selected = self._selected_shapes()
        if not selected:
            return
        self._clipboard = [s.clone(new_id=False) for s in selected]
        self._paste_count = 0

    def cut_selected(self) -> None:
        if not self.selected_ids:
            return
        self.copy_selected()
        self.delete_selected()

    def paste_clipboard(self) -> None:
        if not self._clipboard:
            return
        self._paste_count += 1
        offset = PASTE_OFFSET * self._paste_count
        pasted = [s.clone(dx=offset, dy=offset, new_id=True) for s in self._clipboard]
        self.history.execute(AddShapesCommand(pasted), self.document)
        self.selected_ids = {s.id for s in pasted}
        self._notify_history_changed()
        self._notify_selection_changed()

    def duplicate_selected(self) -> None:
        selected = self._selected_shapes()
        if not selected:
            return
        dupes = [s.clone(dx=PASTE_OFFSET, dy=PASTE_OFFSET, new_id=True) for s in selected]
        self.history.execute(AddShapesCommand(dupes), self.document)
        self.selected_ids = {s.id for s in dupes}
        self._notify_history_changed()
        self._notify_selection_changed()

    def nudge_selected(self, dx: float, dy: float) -> None:
        selected = self._selected_shapes()
        if not selected:
            return
        before = {s.id: ShapeTransform.from_shape(s) for s in selected}
        after = {
            s.id: ShapeTransform(
                x=s.x + dx,
                y=s.y + dy,
                width=s.width,
                height=s.height,
                rotation=s.rotation,
            )
            for s in selected
        }
        cmd = TransformShapesCommand(before, after, coalesce_key='nudge')
        self.history.execute(cmd, self.document)
        self._notify_history_changed()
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

    def _find_bindable_shape(self, wx: float, wy: float, exclude_id: str | None = None) -> Shape | None:
        tol = HIT_TOLERANCE_PX / max(self.camera.zoom, 1e-6)
        candidates = [
            s for s in self.document.shapes
            if s.id != exclude_id and s.type in (ShapeType.RECTANGLE, ShapeType.ELLIPSE, ShapeType.DIAMOND)
        ]
        return hit_test_shapes(candidates, wx, wy, tolerance=tol)

    def _erase_at(self, wx: float, wy: float) -> None:
        tol = HIT_TOLERANCE_PX / max(self.camera.zoom, 1e-6)
        hit = hit_test_shapes(self.document.shapes, wx, wy, tolerance=tol)
        if hit is not None and hit.id not in self._erased_ids:
            self._erased_ids.append(hit.id)
            cmd = DeleteShapesCommand(self.document, [hit.id])
            self.history.execute(cmd, self.document)
            self.document.update_bindings()
            self.selected_ids.discard(hit.id)
            self._notify_history_changed()
            self._notify_selection_changed()

    def _update_hover_cursor(self, x: float, y: float) -> None:
        if self._space_pressed or self._interaction is not None:
            return
        if self.active_tool != Tool.SELECT:
            self.set_cursor_from_name(self._default_cursor())
            return
        wx, wy = self.camera.screen_to_world(x, y)
        selected = self._selected_shapes()
        if len(selected) == 1:
            shape = selected[0]
            handle = hit_test_handle(
                shape.normalized_bounds(),
                wx,
                wy,
                self.camera.zoom,
                rotation=shape.rotation,
            )
            if handle is not None:
                self.set_cursor_from_name(_HANDLE_CURSORS.get(handle, 'default'))
                return
        tol = HIT_TOLERANCE_PX / max(self.camera.zoom, 1e-6)
        hit = hit_test_shapes(self.document.shapes, wx, wy, tolerance=tol)
        self.set_cursor_from_name('move' if hit is not None else 'default')

    def _on_motion(self, _controller, x: float, y: float) -> None:
        self._pointer_x = x
        self._pointer_y = y
        self._update_hover_cursor(x, y)

    def _on_drag_begin(self, gesture: Gtk.GestureDrag, start_x: float, start_y: float) -> None:
        self.grab_focus()
        button = gesture.get_current_button()
        state = gesture.get_current_event_state()
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)

        if button == Gdk.BUTTON_MIDDLE or (button == Gdk.BUTTON_PRIMARY and self._space_pressed):
            self._interaction = 'pan'
            self._pan_last_x = 0.0
            self._pan_last_y = 0.0
            self.set_cursor_from_name('grabbing')
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            return

        if button != Gdk.BUTTON_PRIMARY:
            self._interaction = None
            return

        wx, wy = self.camera.screen_to_world(start_x, start_y)
        self._drag_start_world = (wx, wy)
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

        if self.active_tool == Tool.TEXT:
            self._interaction = None
            tol = HIT_TOLERANCE_PX / max(self.camera.zoom, 1e-6)
            hit = hit_test_shapes(self.document.shapes, wx, wy, tolerance=tol)
            if hit is not None and hit.type == ShapeType.TEXT:
                self.emit('text-edit-requested', hit.id, hit.x, hit.y)
            else:
                self.emit('text-edit-requested', '', wx, wy)
            return

        if self.active_tool == Tool.ERASER:
            self._interaction = 'erase'
            self._erased_ids.clear()
            self._erase_at(wx, wy)
            return

        if self.active_tool.is_shape_tool:
            self._interaction = 'draw'
            stype = self.active_tool.to_shape_type()
            extra = {}
            if stype == ShapeType.FREEHAND:
                extra['points'] = [(0.0, 0.0)]
            elif stype == ShapeType.ARROW:
                target = self._find_bindable_shape(wx, wy)
                if target is not None:
                    extra['start_binding'] = target.id
                    wx, wy = shape_center(target)
                    self._drag_start_world = (wx, wy)
            self._draft_shape = new_shape(stype, wx, wy, 0.0, 0.0, style=self.active_style, **extra)
            return

        # Select tool: check handles of single selected shape first
        selected = self._selected_shapes()
        if len(selected) == 1:
            shape = selected[0]
            handle = hit_test_handle(
                shape.normalized_bounds(),
                wx,
                wy,
                self.camera.zoom,
                rotation=shape.rotation,
            )
            if handle == ROTATE_HANDLE:
                self._interaction = 'rotate'
                cx, cy = shape_center(shape)
                self._rotate_shape_id = shape.id
                self._rotate_center = (cx, cy)
                self._rotate_start_angle = math.atan2(wy - cy, wx - cx)
                self._rotate_initial_rotation = shape.rotation
                self._transform_before = {shape.id: ShapeTransform.from_shape(shape)}
                self.set_cursor_from_name('grabbing')
                return
            if handle is not None:
                self._interaction = 'resize'
                self._resize_handle = handle
                self._resize_shape_id = shape.id
                self._resize_start_bounds = shape.normalized_bounds()
                self._transform_before = {shape.id: ShapeTransform.from_shape(shape)}
                self.set_cursor_from_name(_HANDLE_CURSORS.get(handle, 'default'))
                return

        tol = HIT_TOLERANCE_PX / max(self.camera.zoom, 1e-6)
        hit = hit_test_shapes(self.document.shapes, wx, wy, tolerance=tol)
        if hit is not None:
            if shift:
                if hit.id in self.selected_ids:
                    self.selected_ids.remove(hit.id)
                else:
                    self.selected_ids.add(hit.id)
                self._notify_selection_changed()
            elif hit.id not in self.selected_ids:
                self.selected_ids = {hit.id}
                self._notify_selection_changed()

            if hit.id in self.selected_ids:
                self._interaction = 'move'
                current_sel = self._selected_shapes()
                self._move_origins = {s.id: (s.x, s.y) for s in current_sel}
                self._transform_before = {s.id: ShapeTransform.from_shape(s) for s in current_sel}
                self.set_cursor_from_name('move')
            else:
                self._interaction = None
            return

        self._interaction = 'marquee'
        self._marquee_base_selection = set(self.selected_ids) if shift else set()
        if not shift and self.selected_ids:
            self.selected_ids.clear()
            self._notify_selection_changed()
        self._marquee_rect = (wx, wy, wx, wy)

    def _on_drag_update(self, gesture: Gtk.GestureDrag, offset_x: float, offset_y: float) -> None:
        if self._interaction == 'pan':
            dx = offset_x - self._pan_last_x
            dy = offset_y - self._pan_last_y
            self._pan_last_x = offset_x
            self._pan_last_y = offset_y
            self.camera.pan_screen(dx, dy)
            self._notify_camera_changed()
            return

        ok, start_x, start_y = gesture.get_start_point()
        if not ok:
            return
        wx, wy = self.camera.screen_to_world(start_x + offset_x, start_y + offset_y)
        sx, sy = self._drag_start_world
        dw = wx - sx
        dh = wy - sy

        if self._interaction == 'erase':
            self._erase_at(wx, wy)
        elif self._interaction == 'draw' and self._draft_shape is not None:
            if self._draft_shape.type == ShapeType.FREEHAND:
                self._draft_shape.points.append((dw, dh))
            elif self._draft_shape.type == ShapeType.ARROW:
                target = self._find_bindable_shape(wx, wy, exclude_id=self._draft_shape.start_binding)
                if target is not None:
                    self._draft_shape.end_binding = target.id
                    tx, ty = shape_center(target)
                    self._draft_shape.width = tx - sx
                    self._draft_shape.height = ty - sy
                else:
                    self._draft_shape.end_binding = None
                    self._draft_shape.width = dw
                    self._draft_shape.height = dh
            else:
                self._draft_shape.width = dw
                self._draft_shape.height = dh
            self.queue_draw()
        elif self._interaction == 'move':
            for shape_id, (ox, oy) in self._move_origins.items():
                shape = self.document.get_shape(shape_id)
                if shape is not None:
                    shape.x = ox + dw
                    shape.y = oy + dh
            self.document.update_bindings(set(self._move_origins.keys()))
            self.queue_draw()
        elif self._interaction == 'resize' and self._resize_shape_id and self._resize_handle:
            shape = self.document.get_shape(self._resize_shape_id)
            if shape is not None:
                if shape.rotation != 0.0:
                    lx, ly = rotate_point(wx, wy, *shape_center(shape), -shape.rotation)
                    lsx, lsy = rotate_point(sx, sy, *shape_center(shape), -shape.rotation)
                    dw_local, dh_local = lx - lsx, ly - lsy
                else:
                    dw_local, dh_local = dw, dh
                new_bounds = apply_resize_to_bounds(
                    self._resize_start_bounds,
                    self._resize_handle,
                    dw_local,
                    dh_local,
                )
                set_shape_bounds(shape, new_bounds)
                self.document.update_bindings({shape.id})
                self.queue_draw()
        elif self._interaction == 'rotate' and self._rotate_shape_id:
            shape = self.document.get_shape(self._rotate_shape_id)
            if shape is not None:
                cx, cy = self._rotate_center
                angle = math.atan2(wy - cy, wx - cx)
                shape.rotation = self._rotate_initial_rotation + (angle - self._rotate_start_angle)
                self.queue_draw()
        elif self._interaction == 'marquee':
            rect = normalize_rect(sx, sy, wx, wy)
            self._marquee_rect = rect
            hits = {s.id for s in shapes_in_marquee(self.document.shapes, rect)}
            self.selected_ids = self._marquee_base_selection | hits
            self.queue_draw()

    def _on_drag_end(self, _gesture: Gtk.GestureDrag, _offset_x: float, _offset_y: float) -> None:
        interaction = self._interaction
        self._interaction = None

        if interaction == 'pan':
            self.set_cursor_from_name('grab' if self._space_pressed else self._default_cursor())
        elif interaction == 'erase':
            self._erased_ids.clear()
        elif interaction == 'draw' and self._draft_shape is not None:
            if self._draft_shape.type == ShapeType.FREEHAND and len(self._draft_shape.points) > 2:
                self._draft_shape.points = simplify_points(self._draft_shape.points, epsilon=1.5)
            if not self._draft_shape.is_degenerate():
                self.history.execute(AddShapesCommand([self._draft_shape]), self.document)
                self.selected_ids = {self._draft_shape.id}
                self._notify_history_changed()
                self._notify_selection_changed()
            self._draft_shape = None
            self.queue_draw()
        elif interaction == 'marquee':
            self._marquee_rect = None
            self._notify_selection_changed()
        elif interaction in ('move', 'resize', 'rotate'):
            after: dict[str, ShapeTransform] = {}
            for sid in self._transform_before:
                shape = self.document.get_shape(sid)
                if shape is not None:
                    after[sid] = ShapeTransform.from_shape(shape)
            if after and after != self._transform_before:
                cmd = TransformShapesCommand(self._transform_before, after)
                self.history.execute(cmd, self.document)
                self._notify_history_changed()
            self._transform_before.clear()
            self._move_origins.clear()
            self._resize_handle = None
            self._resize_shape_id = None
            self._rotate_shape_id = None
            self._update_hover_cursor(self._pointer_x, self._pointer_y)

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
            if self._interaction is None:
                self.set_cursor_from_name('grab')
            return True

        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)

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
            if keyval in (Gdk.KEY_z, Gdk.KEY_Z):
                self.redo() if shift else self.undo()
                return True
            if keyval in (Gdk.KEY_y, Gdk.KEY_Y):
                self.redo()
                return True
            if keyval in (Gdk.KEY_a, Gdk.KEY_A):
                self.select_all()
                return True
            if keyval in (Gdk.KEY_c, Gdk.KEY_C):
                self.copy_selected()
                return True
            if keyval in (Gdk.KEY_x, Gdk.KEY_X):
                self.cut_selected()
                return True
            if keyval in (Gdk.KEY_v, Gdk.KEY_V):
                self.paste_clipboard()
                return True
            if keyval in (Gdk.KEY_d, Gdk.KEY_D):
                self.duplicate_selected()
                return True
            if keyval in (Gdk.KEY_bracketright, Gdk.KEY_braceright):
                self._reorder_selected('front' if (shift or keyval == Gdk.KEY_braceright) else 'forward')
                return True
            if keyval in (Gdk.KEY_bracketleft, Gdk.KEY_braceleft):
                self._reorder_selected('back' if (shift or keyval == Gdk.KEY_braceleft) else 'backward')
                return True
            return False

        if keyval == Gdk.KEY_Escape:
            self.clear_selection()
            self.set_tool(Tool.SELECT)
            return True
        if keyval in (Gdk.KEY_Delete, Gdk.KEY_BackSpace):
            self.delete_selected()
            return True

        step = NUDGE_STEP_LARGE if shift else NUDGE_STEP
        nudge_map = {
            Gdk.KEY_Left: (-step, 0.0),
            Gdk.KEY_Right: (step, 0.0),
            Gdk.KEY_Up: (0.0, -step),
            Gdk.KEY_Down: (0.0, step),
        }
        if keyval in nudge_map and self.selected_ids:
            self.nudge_selected(*nudge_map[keyval])
            return True

        tool_keys = {
            Gdk.KEY_v: Tool.SELECT,
            Gdk.KEY_r: Tool.RECTANGLE,
            Gdk.KEY_o: Tool.ELLIPSE,
            Gdk.KEY_e: Tool.ELLIPSE,
            Gdk.KEY_d: Tool.DIAMOND,
            Gdk.KEY_l: Tool.LINE,
            Gdk.KEY_a: Tool.ARROW,
            Gdk.KEY_p: Tool.FREEHAND,
            Gdk.KEY_t: Tool.TEXT,
            Gdk.KEY_x: Tool.ERASER,
        }
        tool = tool_keys.get(keyval)
        if tool is not None:
            self.set_tool(tool)
            return True

        return False

    def _on_key_released(self, _controller, keyval: int, _keycode: int, _state: Gdk.ModifierType) -> None:
        if keyval == Gdk.KEY_space:
            self._space_pressed = False
            if self._interaction is None:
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
            selected_ids=self.selected_ids,
            marquee_rect=self._marquee_rect,
        )
