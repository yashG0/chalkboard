# SPDX-License-Identifier: GPL-3.0-or-later
"""Custom GTK4 infinite canvas widget with fluid tldraw-style interaction."""

import io
import math
import time

import cairo
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Graphene, Gtk

from ..core.camera import Camera
from ..core.changes import CreateShape, DeleteShape
from ..core.document import Document, connector_lane_offsets
from ..core.freehand import simplify_points_with_pressures
from ..core.geometry import (
    apply_resize_to_bounds,
    arrow_midpoint,
    normalize_rect,
    project_curve_offset,
    rotate_point,
    set_shape_bounds,
    shape_center,
)
from ..core.history import (
    AddShapesCommand,
    ChangeCurveCommand,
    DeleteShapesCommand,
    History,
    ReorderShapesCommand,
    ShapeTransform,
    TransformShapesCommand,
    UpdateFieldsCommand,
    UpdateTextCommand,
)
from ..core.hit_test import (
    ROTATE_HANDLE,
    hit_test_bend_handle,
    hit_test_handle,
    hit_test_line_endpoint,
    hit_test_shapes,
    hit_test_table_add_field,
    shapes_in_marquee,
    table_hit_part,
)
from ..core.interaction import (
    constrain_angle_delta,
    constrain_box_delta,
    ease_out_cubic,
    edge_autoscroll_velocity,
    fit_camera_to_shapes,
    is_drag_past_threshold,
)
from ..core.geometry import (
    combined_bounds,
    compute_connector_endpoints,
    normalized_anchor_for_point,
    resolve_anchor_point,
)
from ..core.shape import (
    TABLE_DEFAULT_TITLE,
    TABLE_DEFAULT_WIDTH,
    TABLE_MIN_WIDTH,
    Shape,
    ShapeType,
    default_table_columns,
    new_id,
    new_shape,
    table_min_height,
)
from ..core.snapping import (
    compute_alignment_transforms,
    compute_distribution_transforms,
    compute_snap,
    snap_candidate_shapes,
)
from ..core.spatial import SpatialGrid
from ..io.container import MAX_ASSET_BYTES, asset_hash
from ..core.style import (
    DEFAULT_FONT_FAMILY,
    DEFAULT_FONT_SIZE,
    Style,
    normalize_font_family,
    normalize_text_align,
)
from ..platform import is_macos
from .grid import draw_grid
from .renderer import (
    ShapeRenderCache,
    draw_binding_preview,
    draw_eraser_trail,
    draw_selection_overlay,
    draw_shape,
    draw_snap_guides,
    measure_shape_text_height,
    measure_text_shape_size,
)
from .tools import Tool

ZOOM_STEP = 1.15
SCROLL_ZOOM_BASE = 1.1
SCROLL_PAN_SCALE = 24.0
HIT_TOLERANCE_PX = 8.0
HANDLE_HIT_RADIUS_PX = 9.0
NUDGE_STEP = 1.0
NUDGE_STEP_LARGE = 10.0
PASTE_OFFSET = 20.0
CAMERA_ANIM_DURATION_S = 0.18
AUTOSCROLL_MARGIN_PX = 40.0
AUTOSCROLL_MAX_SPEED = 14.0
ROTATE_SNAP_RAD = math.radians(15.0)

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


def estimate_text_size(text: str, font_size: float, font_family: str = DEFAULT_FONT_FAMILY) -> tuple[float, float]:
    """Measure a bounding box for a standalone text shape using Pango."""
    return measure_text_shape_size(text, font_size, font_family)


class ChalkboardCanvas(Gtk.Widget):
    """Infinite canvas with pan, zoom, drawing, manipulation, and render cache."""

    __gtype_name__ = 'ChalkboardCanvas'

    __gsignals__ = {
        'camera-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'tool-changed': (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        'tool-lock-changed': (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
        'selection-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'history-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'text-edit-requested': (GObject.SignalFlags.RUN_FIRST, None, (str, float, float)),
        'table-edit-requested': (GObject.SignalFlags.RUN_FIRST, None, (str, int)),
        'text-options-changed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'canvas-blank-clicked': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'escape-pressed': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'file-open-requested': (GObject.SignalFlags.RUN_FIRST, None, (str,)),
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
        self.tool_locked: bool = False
        self.active_style: Style = Style()
        self.active_font_family: str = DEFAULT_FONT_FAMILY
        self.active_font_size: float = DEFAULT_FONT_SIZE
        self.active_text_align: str | None = None
        self.background_style: str = 'grid'
        self.show_origin_axes: bool = True
        self.corner_radius: int = 8
        self.page_mode: bool = False
        self.page_preset: str = 'slide_16_9'
        self.selected_ids: set[str] = set()
        self.assets: dict[str, bytes] = {}
        self._clipboard: list[Shape] = []
        self._paste_count = 0
        self._render_cache = ShapeRenderCache()
        self._spatial_grid = SpatialGrid()

        self._style_manager = Adw.StyleManager.get_default()
        self._style_manager.connect('notify::dark', lambda *_: self.queue_draw())
        self._style_manager.connect('notify::accent-color', lambda *_: self.queue_draw())

        self._pointer_x = 0.0
        self._pointer_y = 0.0
        self._space_pressed = False
        self._shift_pressed = False
        self._ctrl_pressed = False
        self._pinch_start_zoom = self.camera.zoom

        # Active gesture state
        self._interaction: str | None = None
        self._pan_start_camera = (0.0, 0.0)
        self._pan_last_x = 0.0
        self._pan_last_y = 0.0
        self._drag_start_world = (0.0, 0.0)
        self._drag_start_screen = (0.0, 0.0)
        self._drag_last_screen = (0.0, 0.0)
        self._move_started = False
        self._pending_alt_duplicate = False
        self._bend_started = False
        self._draft_shape: Shape | None = None
        self._marquee_rect: tuple[float, float, float, float] | None = None
        self._marquee_base_selection: set[str] = set()
        self._move_origins: dict[str, tuple[float, float]] = {}
        self._transform_before: dict[str, ShapeTransform] = {}
        self._alt_duplicated_ids: list[str] = []
        self._resize_handle: str | None = None
        self._resize_shape_id: str | None = None
        self._resize_start_bounds = (0.0, 0.0, 0.0, 0.0)
        self._resize_initial_font_size: float | None = None
        self._rotate_shape_id: str | None = None
        self._rotate_center = (0.0, 0.0)
        self._rotate_start_angle = 0.0
        self._rotate_initial_rotation = 0.0
        self._bend_shape_id: str | None = None
        self._bend_initial_offset = 0.0
        self._endpoint_shape_id: str | None = None
        self._endpoint_which: str | None = None
        self._endpoint_before: dict[str, dict] = {}
        self._endpoint_affected_targets: set[str] = set()
        self._binding_preview_id: str | None = None
        self._snap_guides: list = []
        self.editing_shape_id: str | None = None
        self.editing_table_row: tuple[str, int] | None = None
        self._live_edit_text: str | None = None
        self._editing_text_wrapped: bool = False
        self._suppress_drag_once = False
        self._edit_text_before: tuple[str, float, float] | None = None
        self._current_stylus_pressure = 0.5
        self._eraser_trail: list[tuple[float, float]] = []
        self._erased_snapshots: list[dict] = []
        self._erased_ids: set[str] = set()

        # Frame-clock tick callbacks for VSync-synced camera animation and autoscroll
        self._anim_id = 0
        self._anim_start_us: int | None = None
        self._anim_start_time = 0.0
        self._anim_from = (0.0, 0.0, 1.0)
        self._anim_to = (0.0, 0.0, 1.0)
        self._autoscroll_id = 0
        self._autoscroll_last_us: int | None = None

        self.set_focusable(True)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.set_cursor_from_name(self._default_cursor())
        self.update_property([Gtk.AccessibleProperty.LABEL], ['Whiteboard Canvas'])

        self._setup_controllers()

    def _setup_controllers(self) -> None:
        motion = Gtk.EventControllerMotion.new()
        motion.connect('motion', self._on_motion)
        self.add_controller(motion)

        click = Gtk.GestureClick.new()
        click.set_button(Gdk.BUTTON_PRIMARY)
        click.connect('pressed', self._on_click_pressed)
        self.add_controller(click)

        drag = Gtk.GestureDrag.new()
        drag.set_button(0)
        drag.connect('drag-begin', self._on_drag_begin)
        drag.connect('drag-update', self._on_drag_update)
        drag.connect('drag-end', self._on_drag_end)
        self.add_controller(drag)
        drag.group(click)

        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.connect('scroll', self._on_scroll)
        self.add_controller(scroll)

        zoom_gesture = Gtk.GestureZoom.new()
        zoom_gesture.connect('begin', self._on_pinch_begin)
        zoom_gesture.connect('scale-changed', self._on_pinch_scale_changed)
        self.add_controller(zoom_gesture)

        stylus = Gtk.GestureStylus.new()
        stylus.connect('down', self._on_stylus_event)
        stylus.connect('motion', self._on_stylus_event)
        stylus.connect('up', lambda *_: setattr(self, '_current_stylus_pressure', 0.5))
        self.add_controller(stylus)

        key_controller = Gtk.EventControllerKey.new()
        key_controller.connect('key-pressed', self._on_key_pressed)
        key_controller.connect('key-released', self._on_key_released)
        self.add_controller(key_controller)

        drop_file = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        drop_file.connect('drop', self._on_drop_file)
        self.add_controller(drop_file)

        drop_text = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.COPY)
        drop_text.connect('drop', self._on_drop_text)
        self.add_controller(drop_text)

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
        self._render_cache.prune({s.id for s in self.document.shapes})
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

    def set_tool_locked(self, locked: bool) -> None:
        if self.tool_locked != locked:
            self.tool_locked = locked
            self.emit('tool-lock-changed', locked)

    def toggle_tool_lock(self) -> None:
        self.set_tool_locked(not self.tool_locked)

    def clear_render_cache(self) -> None:
        self._render_cache.clear()

    def _animations_enabled(self) -> bool:
        settings = Gtk.Settings.get_default()
        return bool(settings.get_property('gtk-enable-animations')) if settings else False

    def _cancel_camera_animation(self) -> None:
        if self._anim_id:
            self.remove_tick_callback(self._anim_id)
            self._anim_id = 0
        self._anim_start_us = None

    def _animate_camera_to(self, target: Camera) -> None:
        self._cancel_camera_animation()
        if not self._animations_enabled() or not self.get_mapped():
            self.camera.x = target.x
            self.camera.y = target.y
            self.camera.zoom = target.zoom
            self._notify_camera_changed()
            return

        self._anim_from = (self.camera.x, self.camera.y, self.camera.zoom)
        self._anim_to = (target.x, target.y, target.zoom)
        self._anim_start_us = None
        self._anim_start_time = time.monotonic()
        self._anim_id = self.add_tick_callback(self._tick_camera_animation)

    def _tick_camera_animation(self, _widget=None, frame_clock=None) -> bool:
        if frame_clock is not None:
            now_us = int(frame_clock.get_frame_time())
            if self._anim_start_us is None:
                self._anim_start_us = now_us
            elapsed = max(0.0, (now_us - self._anim_start_us) / 1_000_000.0)
        else:
            elapsed = max(0.0, time.monotonic() - self._anim_start_time)
        t = min(1.0, elapsed / CAMERA_ANIM_DURATION_S)
        eased = ease_out_cubic(t)
        fx, fy, fz = self._anim_from
        tx, ty, tz = self._anim_to
        self.camera.x = fx + (tx - fx) * eased
        self.camera.y = fy + (ty - fy) * eased
        self.camera.zoom = fz + (tz - fz) * eased
        self._notify_camera_changed()
        if t >= 1.0:
            self._anim_id = 0
            self._anim_start_us = None
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def zoom_to_fit(self) -> None:
        """Smoothly frame all shapes in the viewport."""
        target = fit_camera_to_shapes(
            self.document.shapes,
            self.get_width(),
            self.get_height(),
            min_zoom=self.camera.min_zoom,
            max_zoom=2.0,
        )
        if target is None:
            self.reset_view()
            return
        self._animate_camera_to(target)

    def zoom_to_selection(self) -> None:
        """Smoothly frame the currently selected shapes in the viewport."""
        selected = self._selected_shapes()
        if not selected:
            self.zoom_to_fit()
            return
        target = fit_camera_to_shapes(
            selected,
            self.get_width(),
            self.get_height(),
            min_zoom=self.camera.min_zoom,
            max_zoom=4.0,
        )
        if target is not None:
            self._animate_camera_to(target)

    def _start_autoscroll(self) -> None:
        if not self._autoscroll_id and self.get_mapped():
            self._autoscroll_last_us = None
            self._autoscroll_id = self.add_tick_callback(self._tick_autoscroll)

    def _stop_autoscroll(self) -> None:
        if self._autoscroll_id:
            self.remove_tick_callback(self._autoscroll_id)
            self._autoscroll_id = 0
        self._autoscroll_last_us = None

    def _tick_autoscroll(self, _widget=None, frame_clock=None) -> bool:
        if self._interaction not in ('draw', 'move', 'resize', 'marquee'):
            self._autoscroll_id = 0
            self._autoscroll_last_us = None
            return GLib.SOURCE_REMOVE
        # Scale velocity by actual frame delta so 60/120/144 Hz feel identical
        dt_scale = 1.0
        if frame_clock is not None:
            now_us = int(frame_clock.get_frame_time())
            if self._autoscroll_last_us is not None:
                dt_s = max(0.0, (now_us - self._autoscroll_last_us) / 1_000_000.0)
                dt_scale = min(3.0, max(0.25, dt_s * 60.0))
            self._autoscroll_last_us = now_us
        vx, vy = edge_autoscroll_velocity(
            self._pointer_x,
            self._pointer_y,
            float(self.get_width()),
            float(self.get_height()),
            margin=AUTOSCROLL_MARGIN_PX,
            max_speed=AUTOSCROLL_MAX_SPEED,
        )
        if vx == 0.0 and vy == 0.0:
            return GLib.SOURCE_CONTINUE
        self.camera.pan_screen(vx * dt_scale, vy * dt_scale)
        self._notify_camera_changed()
        self._apply_drag_at_screen(self._pointer_x, self._pointer_y)
        return GLib.SOURCE_CONTINUE

    def cancel_active_gesture(self) -> bool:
        """Cancel any in-progress drag/draw/edit gesture and revert preview state."""
        interaction = self._interaction
        if interaction is None:
            return False
        self._interaction = None
        self._stop_autoscroll()

        if interaction == 'pan':
            self.camera.x, self.camera.y = self._pan_start_camera
            self._notify_camera_changed()
        elif interaction == 'draw':
            self._draft_shape = None
            self._binding_preview_id = None
        elif interaction == 'bend' and self._bend_shape_id:
            shape = self.document.get_shape(self._bend_shape_id)
            if shape is not None:
                shape.curve_offset = self._bend_initial_offset
                self.document.bump_revision()
            self._bend_shape_id = None
            self._bend_started = False
        elif interaction == 'endpoint' and self._endpoint_shape_id:
            for sid, fields in self._endpoint_before.items():
                shape = self.document.get_shape(sid)
                if shape is not None:
                    for key, val in fields.items():
                        setattr(shape, key, val)
            if self._endpoint_before:
                self.document.bump_revision()
            self._endpoint_shape_id = None
            self._endpoint_which = None
            self._endpoint_before.clear()
            self._endpoint_affected_targets.clear()
            self._binding_preview_id = None
        elif interaction == 'marquee':
            self._marquee_rect = None
            self.selected_ids = set(self._marquee_base_selection)
            self._notify_selection_changed()
        elif interaction in ('move', 'resize', 'rotate'):
            self._snap_guides.clear()
            self._move_started = False
            self._pending_alt_duplicate = False
            if self._alt_duplicated_ids:
                self.document.apply([DeleteShape(shape_id=sid) for sid in self._alt_duplicated_ids])
                self._alt_duplicated_ids.clear()
            else:
                for sid, tf in self._transform_before.items():
                    shape = self.document.get_shape(sid)
                    if shape is not None:
                        shape.x = tf.x
                        shape.y = tf.y
                        shape.width = tf.width
                        shape.height = tf.height
                        shape.rotation = tf.rotation
                        if sid == self._resize_shape_id and self._resize_initial_font_size is not None:
                            shape.font_size = self._resize_initial_font_size
                self.document.update_bindings(set(self._transform_before.keys()))
                self.document.bump_revision()
            self._transform_before.clear()
            self._move_origins.clear()
            self._resize_handle = None
            self._resize_shape_id = None
            self._resize_initial_font_size = None
            self._rotate_shape_id = None
        elif interaction == 'erase' and self._erased_snapshots:
            self.document.apply([
                CreateShape(shape_id=snap['id'], data=snap)
                for snap in self._erased_snapshots
            ])
            self._erased_snapshots.clear()
            self._erased_ids.clear()
            self._eraser_trail.clear()
        elif interaction == 'erase':
            self._eraser_trail.clear()

        self.set_cursor_from_name('grab' if self._space_pressed else self._default_cursor())
        self.queue_draw()
        return True

    def begin_text_edit(self, shape_id: str) -> None:
        """Record the pre-edit text snapshot so the entire session is one undo step."""
        self.editing_shape_id = shape_id or None
        if shape_id:
            shape = self.document.get_shape(shape_id)
            if shape is not None:
                init_text = shape.table_title if shape.type == ShapeType.TABLE else shape.text
                self._live_edit_text = init_text
                self._edit_text_before = (init_text, shape.width, shape.height)
                if shape.type == ShapeType.TEXT and shape.text:
                    nat_w, _nat_h = measure_text_shape_size(shape.text, shape.font_size, shape.font_family)
                    self._editing_text_wrapped = shape.width > 0.0 and shape.width < nat_w - 4.0
                else:
                    self._editing_text_wrapped = False
                self.queue_draw()
                return
        self._live_edit_text = None
        self._edit_text_before = None
        self._editing_text_wrapped = False
        self.queue_draw()

    def preview_shape_text(self, shape_id: str, text: str) -> bool:
        """Update live text cutout (lines/arrows) or grow box/text dimensions while typing."""
        self._live_edit_text = text
        if not shape_id:
            return True
        shape = self.document.get_shape(shape_id)
        if shape is None:
            return False
        if shape.type == ShapeType.TEXT:
            self.queue_draw()
            return True
        if shape.type in (ShapeType.LINE, ShapeType.ARROW):
            self.queue_draw()
            return False
        if shape.type not in (
            ShapeType.RECTANGLE,
            ShapeType.ELLIPSE,
            ShapeType.DIAMOND,
            ShapeType.CYLINDER,
            ShapeType.NOTE,
        ):
            return False
        base_h = self._edit_text_before[2] if self._edit_text_before else shape.height
        probe = shape.clone(new_id=False)
        probe.height = base_h
        needed_h = measure_shape_text_height(probe, text)
        target_h = needed_h if abs(needed_h) > abs(base_h) else base_h
        if abs(target_h - shape.height) > 0.5:
            shape.height = target_h
            self.document.update_bindings({shape.id})
            self.document.bump_revision()
            self.queue_draw()
            return True
        return False

    def apply_text_options(
        self,
        *,
        font_family: str | None = None,
        font_size: float | None = None,
        text_align: str | None = None,
        live_text: str | None = None,
    ) -> bool:
        """Apply font family, size, and/or alignment to selection as one undo step."""
        fields_to_set: dict = {}
        if font_family is not None:
            norm_fam = normalize_font_family(font_family)
            self.active_font_family = norm_fam
            fields_to_set['font_family'] = norm_fam
        if font_size is not None:
            size_val = max(6.0, float(font_size))
            self.active_font_size = size_val
            fields_to_set['font_size'] = size_val
        if text_align is not None:
            norm_align = normalize_text_align(text_align)
            if norm_align is not None:
                self.active_text_align = norm_align
                fields_to_set['text_align'] = norm_align
        if not fields_to_set:
            return False

        target_ids = set(self.selected_ids)
        if self.editing_shape_id:
            target_ids.add(self.editing_shape_id)
        targets = [s for s in self.document.shapes if s.id in target_ids]
        if not targets:
            self.emit('text-options-changed')
            return False

        before: dict[str, dict] = {}
        after: dict[str, dict] = {}
        for s in targets:
            b_fields: dict = {}
            a_fields: dict = {}
            for k, v in fields_to_set.items():
                if getattr(s, k) != v:
                    b_fields[k] = getattr(s, k)
                    a_fields[k] = v

            if not a_fields:
                continue

            eff_text = live_text if (live_text is not None and s.id == self.editing_shape_id) else s.text
            probe = s.clone(new_id=False)
            for k, v in a_fields.items():
                setattr(probe, k, v)

            if s.type == ShapeType.TEXT and eff_text:
                nw, nh = measure_text_shape_size(eff_text, probe.font_size, probe.font_family)
                if abs(nw - s.width) > 0.5 or abs(nh - s.height) > 0.5:
                    b_fields['width'], b_fields['height'] = s.width, s.height
                    a_fields['width'], a_fields['height'] = nw, nh
            elif s.type in (
                ShapeType.RECTANGLE,
                ShapeType.ELLIPSE,
                ShapeType.DIAMOND,
                ShapeType.CYLINDER,
                ShapeType.NOTE,
            ) and eff_text:
                new_h = measure_shape_text_height(probe, eff_text)
                if abs(new_h) > abs(s.height) + 0.5:
                    b_fields['height'] = s.height
                    a_fields['height'] = new_h

            before[s.id] = b_fields
            after[s.id] = a_fields

        if after:
            self.history.execute(UpdateFieldsCommand(before, after), self.document)
            self.document.update_bindings(set(after.keys()))
            if self.editing_shape_id and self.editing_shape_id in after:
                edited = self.document.get_shape(self.editing_shape_id)
                if edited is not None and self._edit_text_before is not None:
                    orig_t, orig_w, orig_h = self._edit_text_before
                    if 'height' in after[edited.id]:
                        self._edit_text_before = (orig_t, orig_w, edited.height)
            self._notify_history_changed()
            self.emit('text-options-changed')
            self.queue_draw()
            return True

        self.emit('text-options-changed')
        return False

    def add_table_column(self, shape_id: str) -> int:
        """Append a new starter column to a Table shape and return its index (or -1)."""
        shape = self.document.get_shape(shape_id)
        if shape is None or shape.type != ShapeType.TABLE:
            return -1
        cols = [dict(c) for c in shape.table_columns]
        cols.append({'name': f'column_{len(cols) + 1}', 'type': 'TEXT', 'key': ''})
        if self.update_table_schema(shape_id, table_columns=cols):
            return len(cols) - 1
        return -1

    def update_table_schema(
        self,
        shape_id: str,
        *,
        table_title: str | None = None,
        table_columns: list[dict[str, str]] | None = None,
    ) -> bool:
        """Update a table shape's title and/or columns as one undoable command."""
        shape = self.document.get_shape(shape_id)
        if shape is None or shape.type != ShapeType.TABLE:
            return False
        before: dict = {}
        after: dict = {}
        if table_title is not None and table_title != shape.table_title:
            before['table_title'] = shape.table_title
            after['table_title'] = table_title
        if table_columns is not None:
            norm_cols = [
                {
                    'name': str(c.get('name', '')),
                    'type': str(c.get('type', '')),
                    'key': str(c.get('key', '')),
                }
                for c in table_columns
            ]
            if norm_cols != shape.table_columns:
                before['table_columns'] = [dict(c) for c in shape.table_columns]
                after['table_columns'] = norm_cols
                min_h = table_min_height(norm_cols)
                if abs(shape.height) < min_h:
                    before['height'] = shape.height
                    after['height'] = math.copysign(min_h, shape.height if shape.height else 1.0)
        if not after:
            return False
        self.history.execute(UpdateFieldsCommand({shape_id: before}, {shape_id: after}), self.document)
        self.document.update_bindings({shape_id})
        self._notify_history_changed()
        self.queue_draw()
        return True

    def commit_text(
        self,
        shape_id: str,
        world_x: float,
        world_y: float,
        text: str,
    ) -> bool:
        before_snap = self._edit_text_before
        was_wrapped = self._editing_text_wrapped
        self.editing_shape_id = None
        self._live_edit_text = None
        self._edit_text_before = None
        self._editing_text_wrapped = False
        text = text.strip()
        if shape_id:
            existing = self.document.get_shape(shape_id)
            if existing is None:
                return False
            if existing.type == ShapeType.TABLE:
                new_title = text or TABLE_DEFAULT_TITLE
                return self.update_table_schema(shape_id, table_title=new_title)
            if before_snap is None:
                before_snap = (existing.text, existing.width, existing.height)
            orig_text, orig_w, orig_h = before_snap

            if existing.type == ShapeType.TEXT:
                if not text:
                    self.history.execute(DeleteShapesCommand(self.document, [shape_id]), self.document)
                    self.selected_ids.discard(shape_id)
                    self._notify_history_changed()
                    self._notify_selection_changed()
                    return True
                if text == orig_text:
                    self.queue_draw()
                    return False
                w, h = measure_text_shape_size(
                    text,
                    existing.font_size,
                    existing.font_family,
                    max_width=orig_w if was_wrapped else None,
                )
                self.history.execute(
                    UpdateTextCommand(shape_id, before_snap, (text, w, h)),
                    self.document,
                )
                self._notify_history_changed()
                self.queue_draw()
                return True

            # Label/text inside rectangle, ellipse, diamond, cylinder, note, frame, or arrow
            if text == orig_text:
                # Revert any temporary height growth if text is unchanged
                existing.height = orig_h
                self.queue_draw()
                return False
            new_h = orig_h
            if existing.type in (
                ShapeType.RECTANGLE,
                ShapeType.ELLIPSE,
                ShapeType.DIAMOND,
                ShapeType.CYLINDER,
                ShapeType.NOTE,
            ) and text:
                probe = existing.clone(new_id=False)
                probe.height = orig_h
                new_h = measure_shape_text_height(probe, text)
            # Restore baseline before executing command so History/apply owns the final state
            existing.text, existing.width, existing.height = orig_text, orig_w, orig_h
            self.history.execute(
                UpdateTextCommand(shape_id, before_snap, (text, orig_w, new_h)),
                self.document,
            )
            self._notify_history_changed()
            self.queue_draw()
            return True

        if not text:
            return False
        font_size = self.active_font_size
        font_family = self.active_font_family
        text_align = self.active_text_align
        w, h = measure_text_shape_size(text, font_size, font_family)
        shape = new_shape(
            ShapeType.TEXT,
            world_x,
            world_y,
            w,
            h,
            style=self.active_style,
            text=text,
            font_size=font_size,
            font_family=font_family,
            text_align=text_align,
        )
        self.history.execute(AddShapesCommand([shape]), self.document)
        self.selected_ids = {shape.id}
        if not self.tool_locked:
            self.set_tool(Tool.SELECT)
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

    def group_selected(self) -> None:
        selected = [s for s in self._selected_shapes() if not s.locked]
        if len(selected) < 2:
            return
        gid = new_id()
        before = {s.id: {'group_id': s.group_id} for s in selected}
        after = {s.id: {'group_id': gid} for s in selected}
        self.history.execute(UpdateFieldsCommand(before, after), self.document)
        self._notify_history_changed()
        self.queue_draw()

    def ungroup_selected(self) -> None:
        selected = [s for s in self._selected_shapes() if s.group_id is not None and not s.locked]
        if not selected:
            return
        before = {s.id: {'group_id': s.group_id} for s in selected}
        after = {s.id: {'group_id': None} for s in selected}
        self.history.execute(UpdateFieldsCommand(before, after), self.document)
        self._notify_history_changed()
        self.queue_draw()

    def toggle_lock_selected(self) -> None:
        selected = self._selected_shapes()
        if not selected:
            return
        target_locked = not all(s.locked for s in selected)
        before = {s.id: {'locked': s.locked} for s in selected}
        after = {s.id: {'locked': target_locked} for s in selected}
        self.history.execute(UpdateFieldsCommand(before, after), self.document)
        self._notify_history_changed()
        self.queue_draw()

    def align_selected(self, mode: str) -> None:
        before, after = compute_alignment_transforms(self._selected_shapes(), mode)
        if after:
            self.history.execute(TransformShapesCommand(before, after), self.document)
            self.document.update_bindings(set(after.keys()))
            self._notify_history_changed()
            self.queue_draw()

    def distribute_selected(self, axis: str) -> None:
        before, after = compute_distribution_transforms(self._selected_shapes(), axis)
        if after:
            self.history.execute(TransformShapesCommand(before, after), self.document)
            self.document.update_bindings(set(after.keys()))
            self._notify_history_changed()
            self.queue_draw()

    def delete_selected(self) -> None:
        ids = [s.id for s in self._selected_shapes() if not s.locked]
        if not ids:
            return
        cmd = DeleteShapesCommand(self.document, ids)
        self.history.execute(cmd, self.document)
        self.document.update_bindings()
        self.selected_ids -= set(ids)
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

    def add_image_bytes(
        self,
        raw_bytes: bytes,
        *,
        world_x: float | None = None,
        world_y: float | None = None,
        max_width: float = 520.0,
    ) -> bool:
        """Add PNG image bytes as a content-addressed ``IMAGE`` shape."""
        if not raw_bytes or len(raw_bytes) > MAX_ASSET_BYTES:
            return False
        try:
            surf = cairo.ImageSurface.create_from_png(io.BytesIO(raw_bytes))
            iw, ih = float(surf.get_width()), float(surf.get_height())
        except Exception:
            return False
        if iw <= 0 or ih <= 0:
            return False

        scale = min(1.0, max_width / iw)
        w, h = iw * scale, ih * scale
        if world_x is None or world_y is None:
            cx, cy = self.camera.screen_to_world(self.get_width() / 2.0, self.get_height() / 2.0)
            world_x = cx - w / 2.0
            world_y = cy - h / 2.0

        aid = asset_hash(raw_bytes)
        self.assets[aid] = raw_bytes
        shape = new_shape(ShapeType.IMAGE, world_x, world_y, w, h, asset_id=aid)
        self.history.execute(AddShapesCommand([shape]), self.document)
        self.selected_ids = {shape.id}
        self._notify_history_changed()
        self._notify_selection_changed()
        return True

    def _on_drop_file(self, _target, value, x: float, y: float) -> bool:
        if not isinstance(value, Gio.File):
            return False
        path = value.get_path()
        if not path:
            return False
        lower = path.lower()
        if lower.endswith('.chalk') or lower.endswith('.json'):
            self.emit('file-open-requested', path)
            return True
        if lower.endswith('.png'):
            try:
                with open(path, 'rb') as fh:
                    data = fh.read()
            except OSError:
                return False
            wx, wy = self.camera.screen_to_world(x, y)
            return self.add_image_bytes(data, world_x=wx, world_y=wy)
        return False

    def _on_drop_text(self, _target, value, x: float, y: float) -> bool:
        if not isinstance(value, str) or not value.strip():
            return False
        wx, wy = self.camera.screen_to_world(x, y)
        return self.commit_text('', wx, wy, value.strip())

    def paste_clipboard(self) -> None:
        if self._clipboard:
            self._paste_count += 1
            offset = PASTE_OFFSET * self._paste_count
            pasted = [s.clone(dx=offset, dy=offset, new_id=True) for s in self._clipboard]
            self.history.execute(AddShapesCommand(pasted), self.document)
            self.selected_ids = {s.id for s in pasted}
            self._notify_history_changed()
            self._notify_selection_changed()
            return

        display = self.get_display()
        if display is None:
            return
        clipboard = display.get_clipboard()
        formats = clipboard.get_formats()
        if formats.contain_gtype(Gdk.Texture):
            def _on_texture(cb, result):
                try:
                    tex = cb.read_texture_finish(result)
                except GLib.Error:
                    return
                if tex is not None:
                    png_bytes = tex.save_to_png_bytes().get_data()
                    self.add_image_bytes(png_bytes)

            clipboard.read_texture_async(None, _on_texture)
        elif formats.contain_gtype(GObject.TYPE_STRING):
            def _on_text(cb, result):
                try:
                    text = cb.read_text_finish(result)
                except GLib.Error:
                    return
                if text and text.strip():
                    cx, cy = self.camera.screen_to_world(self.get_width() / 2.0, self.get_height() / 2.0)
                    self.commit_text('', cx, cy, text.strip())

            clipboard.read_text_async(None, _on_text)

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
        selected = [s for s in self._selected_shapes() if not s.locked]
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
        self._cancel_camera_animation()
        ax, ay = self._zoom_anchor()
        self.camera.zoom_at(ax, ay, ZOOM_STEP)
        self._notify_camera_changed()

    def zoom_out(self) -> None:
        self._cancel_camera_animation()
        ax, ay = self._zoom_anchor()
        self.camera.zoom_at(ax, ay, 1.0 / ZOOM_STEP)
        self._notify_camera_changed()

    def reset_view(self) -> None:
        target = Camera(zoom=1.0, min_zoom=self.camera.min_zoom, max_zoom=self.camera.max_zoom)
        width = self.get_width()
        height = self.get_height()
        if width > 0 and height > 0:
            target.center_on(0.0, 0.0, width, height)
        self._animate_camera_to(target)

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
            if s.id != exclude_id and s.type in (
                ShapeType.RECTANGLE,
                ShapeType.ELLIPSE,
                ShapeType.DIAMOND,
                ShapeType.CYLINDER,
                ShapeType.TABLE,
            )
        ]
        return hit_test_shapes(candidates, wx, wy, tolerance=tol)

    def _on_stylus_event(self, gesture: Gtk.GestureStylus, _x: float, _y: float) -> None:
        ok, pressure = gesture.get_axis(Gdk.AxisUse.PRESSURE)
        if ok:
            self._current_stylus_pressure = max(0.05, min(1.0, pressure))

    def _erase_at(self, wx: float, wy: float) -> None:
        self._eraser_trail.append((wx, wy))
        if len(self._eraser_trail) > 18:
            self._eraser_trail.pop(0)
        tol = HIT_TOLERANCE_PX / max(self.camera.zoom, 1e-6)
        hit = hit_test_shapes(self.document.shapes, wx, wy, tolerance=tol)
        if hit is not None and hit.id not in self._erased_ids:
            self._erased_ids.add(hit.id)
            self._erased_snapshots.append(hit.to_dict())
            self.document.apply([DeleteShape(shape_id=hit.id)])
            self.selected_ids.discard(hit.id)
        self.queue_draw()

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
            if shape.type in (ShapeType.ARROW, ShapeType.LINE) and not shape.locked:
                ep = hit_test_line_endpoint(
                    shape,
                    wx,
                    wy,
                    self.camera.zoom,
                    radius_px=HANDLE_HIT_RADIUS_PX + 2.0,
                )
                if ep is not None:
                    self.set_cursor_from_name('grab')
                    return
                if shape.type == ShapeType.ARROW and hit_test_bend_handle(shape, wx, wy, self.camera.zoom):
                    self.set_cursor_from_name('grab')
                    return
            if shape.type == ShapeType.TABLE and hit_test_table_add_field(shape, wx, wy, self.camera.zoom):
                self.set_cursor_from_name('pointer')
                return
            handle = hit_test_handle(
                shape.normalized_bounds(),
                wx,
                wy,
                self.camera.zoom,
                rotation=shape.rotation,
                radius_px=HANDLE_HIT_RADIUS_PX,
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

    def _on_click_pressed(self, _gesture: Gtk.GestureClick, n_press: int, x: float, y: float) -> None:
        if n_press != 2 or self._space_pressed:
            return
        wx, wy = self.camera.screen_to_world(x, y)
        tol = HIT_TOLERANCE_PX / max(self.camera.zoom, 1e-6)
        hit = hit_test_shapes(self.document.shapes, wx, wy, tolerance=tol)
        if hit is not None and hit.type == ShapeType.TABLE:
            self.cancel_active_gesture()
            self._suppress_drag_once = True
            self.selected_ids = {hit.id}
            self._notify_selection_changed()
            part, row_idx = table_hit_part(hit, wx, wy)
            if part == 'row' and row_idx >= 0:
                self.emit('table-edit-requested', hit.id, row_idx)
            else:
                x1, y1, _x2, _y2 = hit.normalized_bounds()
                self.emit('text-edit-requested', hit.id, x1, y1)
        elif hit is not None and hit.type in (
            ShapeType.TEXT,
            ShapeType.RECTANGLE,
            ShapeType.ELLIPSE,
            ShapeType.DIAMOND,
            ShapeType.CYLINDER,
            ShapeType.LINE,
            ShapeType.ARROW,
            ShapeType.FRAME,
            ShapeType.NOTE,
        ):
            self.cancel_active_gesture()
            self._suppress_drag_once = True
            self.selected_ids = {hit.id}
            self._notify_selection_changed()
            if hit.type == ShapeType.TEXT:
                cx, cy = (hit.x, hit.y)
            elif hit.type in (ShapeType.LINE, ShapeType.ARROW):
                cx, cy = arrow_midpoint(
                    hit.x,
                    hit.y,
                    hit.x + hit.width,
                    hit.y + hit.height,
                    hit.curve_offset,
                )
            else:
                cx, cy = shape_center(hit)
            self.emit('text-edit-requested', hit.id, cx, cy)
        elif hit is None and self.active_tool in (Tool.SELECT, Tool.TEXT):
            self.cancel_active_gesture()
            self._suppress_drag_once = True
            self.emit('text-edit-requested', '', wx, wy)

    def _on_drag_begin(self, gesture: Gtk.GestureDrag, start_x: float, start_y: float) -> None:
        if self._suppress_drag_once:
            self._suppress_drag_once = False
            self._interaction = None
            return
        self.grab_focus()
        self._cancel_camera_animation()
        button = gesture.get_current_button()
        state = gesture.get_current_event_state()
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        alt = bool(state & Gdk.ModifierType.ALT_MASK)
        self._shift_pressed = shift
        self._drag_start_screen = (start_x, start_y)
        self._drag_last_screen = (start_x, start_y)
        self._move_started = False
        self._pending_alt_duplicate = False
        self._bend_started = False

        if button == Gdk.BUTTON_MIDDLE or (button == Gdk.BUTTON_PRIMARY and self._space_pressed):
            self._interaction = 'pan'
            self._pan_start_camera = (self.camera.x, self.camera.y)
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
            self._erased_snapshots.clear()
            self._erased_ids.clear()
            self._eraser_trail.clear()
            self._erase_at(wx, wy)
            return

        if self.active_tool.is_shape_tool:
            if self.selected_ids:
                self.selected_ids.clear()
                self._notify_selection_changed()
            self._interaction = 'draw'
            self._start_autoscroll()
            stype = self.active_tool.to_shape_type()
            extra = {}
            if self.active_tool == Tool.HIGHLIGHTER:
                extra['points'] = [(0.0, 0.0)]
                extra['is_highlighter'] = True
            elif self.active_tool == Tool.FRAME:
                extra['text'] = 'Frame'
            elif self.active_tool == Tool.TABLE:
                extra['table_title'] = TABLE_DEFAULT_TITLE
                extra['table_columns'] = default_table_columns()
                extra['font_family'] = 'sans'
            elif self.active_tool == Tool.NOTE:
                extra['style'] = Style(stroke='#b8a232', fill='#fff3a0', stroke_width=1.0)
            elif stype == ShapeType.FREEHAND:
                extra['points'] = [(0.0, 0.0)]
                extra['pressures'] = [self._current_stylus_pressure]
            elif stype == ShapeType.ARROW:
                target = self._find_bindable_shape(wx, wy)
                if target is not None:
                    extra['start_binding'] = target.id
                    extra['start_anchor'] = normalized_anchor_for_point(target, wx, wy)
                    self._binding_preview_id = target.id
                    wx, wy = resolve_anchor_point(target, extra['start_anchor'], wx, wy)
                    self._drag_start_world = (wx, wy)
                else:
                    self._binding_preview_id = None
            shape_style = extra.pop('style', self.active_style)
            shape_font_family = extra.pop('font_family', self.active_font_family)
            self._draft_shape = new_shape(
                stype,
                wx,
                wy,
                0.0,
                0.0,
                style=shape_style,
                font_size=self.active_font_size,
                font_family=shape_font_family,
                text_align=self.active_text_align,
                **extra,
            )
            return

        selected = self._selected_shapes()
        if len(selected) == 1:
            shape = selected[0]
            if shape.type in (ShapeType.ARROW, ShapeType.LINE) and not shape.locked:
                ep = hit_test_line_endpoint(
                    shape,
                    wx,
                    wy,
                    self.camera.zoom,
                    radius_px=HANDLE_HIT_RADIUS_PX + 2.0,
                )
                if ep is not None:
                    self._interaction = 'endpoint'
                    self._start_autoscroll()
                    self._endpoint_shape_id = shape.id
                    self._endpoint_which = ep
                    self._endpoint_before = {
                        shape.id: {
                            'x': shape.x,
                            'y': shape.y,
                            'width': shape.width,
                            'height': shape.height,
                            'start_binding': shape.start_binding,
                            'end_binding': shape.end_binding,
                            'start_anchor': shape.start_anchor,
                            'end_anchor': shape.end_anchor,
                        }
                    }
                    self._endpoint_affected_targets = {
                        tid for tid in (shape.start_binding, shape.end_binding) if tid
                    }
                    self._binding_preview_id = None
                    self.set_cursor_from_name('grabbing')
                    return
            if shape.type == ShapeType.ARROW and hit_test_bend_handle(shape, wx, wy, self.camera.zoom):
                self._interaction = 'bend'
                self._bend_shape_id = shape.id
                self._bend_initial_offset = shape.curve_offset
                self._bend_started = False
                self.set_cursor_from_name('grabbing')
                return
            if shape.type == ShapeType.TABLE and hit_test_table_add_field(shape, wx, wy, self.camera.zoom):
                self._interaction = None
                new_idx = self.add_table_column(shape.id)
                if new_idx >= 0:
                    self.emit('table-edit-requested', shape.id, new_idx)
                return
            handle = hit_test_handle(
                shape.normalized_bounds(),
                wx,
                wy,
                self.camera.zoom,
                rotation=shape.rotation,
                radius_px=HANDLE_HIT_RADIUS_PX,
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
                self._start_autoscroll()
                self._resize_handle = handle
                self._resize_shape_id = shape.id
                self._resize_start_bounds = shape.normalized_bounds()
                self._resize_initial_font_size = (
                    shape.font_size if shape.type == ShapeType.TEXT else None
                )
                self._transform_before = {shape.id: ShapeTransform.from_shape(shape)}
                self.set_cursor_from_name(_HANDLE_CURSORS.get(handle, 'default'))
                return

        tol = HIT_TOLERANCE_PX / max(self.camera.zoom, 1e-6)
        hit = hit_test_shapes(self.document.shapes, wx, wy, tolerance=tol)
        if hit is None and not shift and len(selected) == 1 and selected[0].type != ShapeType.FRAME:
            s = selected[0]
            cx, cy = shape_center(s)
            lx, ly = rotate_point(wx, wy, cx, cy, -s.rotation)
            x1, y1, x2, y2 = s.normalized_bounds()
            if (x1 - tol) <= lx <= (x2 + tol) and (y1 - tol) <= ly <= (y2 + tol):
                hit = s
        elif hit is None and not shift and len(selected) > 1:
            # tldraw-style: dragging anywhere inside the multi-selection box moves all selected shapes
            sel_bounds = combined_bounds(selected)
            if sel_bounds is not None:
                sx1, sy1, sx2, sy2 = sel_bounds
                if (sx1 - tol) <= wx <= (sx2 + tol) and (sy1 - tol) <= wy <= (sy2 + tol):
                    movable = [s for s in selected if not s.locked]
                    if movable:
                        self._interaction = 'move'
                        self._move_started = False
                        self._pending_alt_duplicate = alt
                        self._alt_duplicated_ids.clear()
                        self._move_origins = {s.id: (s.x, s.y) for s in movable}
                        self._transform_before = {s.id: ShapeTransform.from_shape(s) for s in movable}
                        self.set_cursor_from_name('move')
                        return
        if hit is not None:
            group_ids = (
                {s.id for s in self.document.shapes if s.group_id == hit.group_id}
                if hit.group_id is not None
                else {hit.id}
            )
            if shift:
                if hit.id in self.selected_ids:
                    self.selected_ids -= group_ids
                else:
                    self.selected_ids |= group_ids
                self._notify_selection_changed()
            elif hit.id not in self.selected_ids:
                self.selected_ids = set(group_ids)
                self._notify_selection_changed()

            if hit.id in self.selected_ids:
                movable = [s for s in self._selected_shapes() if not s.locked]
                if not movable:
                    self._interaction = None
                    return
                self._interaction = 'move'
                self._move_started = False
                self._pending_alt_duplicate = alt
                self._alt_duplicated_ids.clear()
                self._move_origins = {s.id: (s.x, s.y) for s in movable}
                self._transform_before = {s.id: ShapeTransform.from_shape(s) for s in movable}
                self.set_cursor_from_name('move')
            else:
                self._interaction = None
            return

        self._interaction = 'marquee'
        self.emit('canvas-blank-clicked')
        self._start_autoscroll()
        self._marquee_base_selection = set(self.selected_ids) if shift else set()
        if not shift and self.selected_ids:
            self.selected_ids.clear()
            self._notify_selection_changed()
        self._marquee_rect = (wx, wy, wx, wy)

    def _on_drag_update(self, gesture: Gtk.GestureDrag, offset_x: float, offset_y: float) -> None:
        state = gesture.get_current_event_state()
        self._shift_pressed = bool(state & Gdk.ModifierType.SHIFT_MASK)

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
        cur_x = start_x + offset_x
        cur_y = start_y + offset_y
        self._pointer_x = cur_x
        self._pointer_y = cur_y
        self._drag_last_screen = (cur_x, cur_y)
        self._apply_drag_at_screen(cur_x, cur_y)

    def _apply_drag_at_screen(self, screen_x: float, screen_y: float) -> None:
        wx, wy = self.camera.screen_to_world(screen_x, screen_y)
        sx, sy = self._drag_start_world
        dw = wx - sx
        dh = wy - sy
        shift = self._shift_pressed

        if self._interaction == 'erase':
            self._erase_at(wx, wy)
        elif self._interaction == 'draw' and self._draft_shape is not None:
            stype = self._draft_shape.type
            if stype == ShapeType.FREEHAND:
                self._draft_shape.points.append((dw, dh))
                if not self._draft_shape.is_highlighter:
                    self._draft_shape.pressures.append(self._current_stylus_pressure)
            elif stype == ShapeType.ARROW:
                target = self._find_bindable_shape(wx, wy, exclude_id=self._draft_shape.start_binding)
                if target is not None:
                    self._draft_shape.end_binding = target.id
                    self._draft_shape.end_anchor = normalized_anchor_for_point(target, wx, wy)
                    self._binding_preview_id = target.id
                    start_shape = (
                        self.document.get_shape(self._draft_shape.start_binding)
                        if self._draft_shape.start_binding
                        else None
                    )
                    if start_shape is not None:
                        lane_offsets = connector_lane_offsets([*self.document.shapes, self._draft_shape])
                        (nsx, nsy), (tx, ty) = compute_connector_endpoints(
                            start_shape,
                            target,
                            lane_offset=lane_offsets.get(self._draft_shape.id, 0.0),
                            start_anchor=self._draft_shape.start_anchor,
                            end_anchor=self._draft_shape.end_anchor,
                        )
                        self._draft_shape.x = nsx
                        self._draft_shape.y = nsy
                        sx, sy = nsx, nsy
                    else:
                        tx, ty = resolve_anchor_point(target, self._draft_shape.end_anchor, sx, sy)
                    self._draft_shape.width = tx - sx
                    self._draft_shape.height = ty - sy
                else:
                    self._draft_shape.end_binding = None
                    self._draft_shape.end_anchor = None
                    self._binding_preview_id = None
                    if self._draft_shape.start_binding:
                        start_shape = self.document.get_shape(self._draft_shape.start_binding)
                        if start_shape is not None:
                            nsx, nsy = resolve_anchor_point(
                                start_shape,
                                self._draft_shape.start_anchor,
                                wx,
                                wy,
                            )
                            self._draft_shape.x = nsx
                            self._draft_shape.y = nsy
                            sx, sy = nsx, nsy
                            dw, dh = wx - sx, wy - sy
                    if shift:
                        dw, dh = constrain_angle_delta(dw, dh)
                    self._draft_shape.width = dw
                    self._draft_shape.height = dh
            elif stype == ShapeType.LINE:
                if shift:
                    dw, dh = constrain_angle_delta(dw, dh)
                self._draft_shape.width = dw
                self._draft_shape.height = dh
            else:
                if shift:
                    dw, dh = constrain_box_delta(dw, dh)
                self._draft_shape.width = dw
                self._draft_shape.height = dh
            self.queue_draw()
        elif self._interaction == 'move':
            if not self._move_started:
                dsx, dsy = self._drag_start_screen
                if not is_drag_past_threshold(screen_x - dsx, screen_y - dsy):
                    return
                self._move_started = True
                self._start_autoscroll()
                if self._pending_alt_duplicate:
                    self._pending_alt_duplicate = False
                    movable_orig = [
                        self.document.get_shape(sid)
                        for sid in self._move_origins
                    ]
                    movable_orig = [s for s in movable_orig if s is not None]
                    if movable_orig:
                        dupes = [s.clone(new_id=True) for s in movable_orig]
                        self.document.apply([
                            CreateShape(shape_id=d.id, data=d.to_dict())
                            for d in dupes
                        ])
                        self._alt_duplicated_ids = [d.id for d in dupes]
                        self.selected_ids = set(self._alt_duplicated_ids)
                        self._move_origins = {d.id: (d.x, d.y) for d in dupes}
                        self._transform_before = {d.id: ShapeTransform.from_shape(d) for d in dupes}
                        self._notify_selection_changed()

            for shape_id, (ox, oy) in self._move_origins.items():
                shape = self.document.get_shape(shape_id)
                if shape is not None:
                    shape.x = ox + dw
                    shape.y = oy + dh

            moving_ids = set(self._move_origins.keys())
            moving_shapes = [
                self.document.get_shape(sid)
                for sid in moving_ids
            ]
            moving_shapes = [s for s in moving_shapes if s is not None]
            self._snap_guides.clear()
            if moving_shapes and not self._ctrl_pressed:
                m_bounds = combined_bounds(moving_shapes)
                others = snap_candidate_shapes(self.document.shapes, moving_ids)
                if m_bounds is not None and others:
                    sdx, sdy, guides = compute_snap(
                        m_bounds,
                        others,
                        threshold=6.0 / max(self.camera.zoom, 1e-6),
                    )
                    if sdx or sdy:
                        for s in moving_shapes:
                            s.x += sdx
                            s.y += sdy
                    self._snap_guides = guides

            self.document.update_bindings(moving_ids)
            self.document.bump_revision()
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
                if shift and self._resize_handle in ('nw', 'ne', 'se', 'sw'):
                    x1, y1, x2, y2 = self._resize_start_bounds
                    base_w = max(1.0, x2 - x1)
                    base_h = max(1.0, y2 - y1)
                    ratio = base_w / base_h
                    if abs(dw_local) >= abs(dh_local) * ratio:
                        dh_local = math.copysign(abs(dw_local) / ratio, dh_local if dh_local else dw_local)
                    else:
                        dw_local = math.copysign(abs(dh_local) * ratio, dw_local if dw_local else dh_local)
                new_bounds = apply_resize_to_bounds(
                    self._resize_start_bounds,
                    self._resize_handle,
                    dw_local,
                    dh_local,
                )
                if shape.type == ShapeType.TEXT and self._resize_initial_font_size is not None:
                    sx1, sy1, sx2, sy2 = self._resize_start_bounds
                    base_h = max(1.0, sy2 - sy1)
                    nx1, ny1, nx2, ny2 = new_bounds
                    new_w = max(24.0, nx2 - nx1)
                    new_h = max(10.0, ny2 - ny1)
                    if self._resize_handle in ('e', 'w'):
                        # Side handles wrap text cleanly within the new width
                        tw, th = measure_text_shape_size(
                            shape.text,
                            shape.font_size,
                            shape.font_family,
                            max_width=new_w,
                        )
                        anchor_x = sx1 if 'e' in self._resize_handle else sx2
                        left = anchor_x if 'e' in self._resize_handle else anchor_x - tw
                        set_shape_bounds(shape, (left, sy1, left + tw, sy1 + th))
                    else:
                        # Corner / vertical handles scale font size proportionally like tldraw
                        base_w = max(1.0, sx2 - sx1)
                        if self._resize_handle in ('n', 's'):
                            scale = new_h / base_h
                        else:
                            scale = max(new_w / base_w, new_h / base_h)
                        new_fs = max(6.0, self._resize_initial_font_size * scale)
                        shape.font_size = new_fs
                        tw, th = measure_text_shape_size(shape.text, new_fs, shape.font_family)
                        left = sx2 - tw if 'w' in self._resize_handle else sx1
                        top = sy2 - th if 'n' in self._resize_handle else sy1
                        set_shape_bounds(shape, (left, top, left + tw, top + th))
                else:
                    if shape.type == ShapeType.TABLE:
                        bx1, by1, bx2, by2 = new_bounds
                        min_h = table_min_height(shape.table_columns)
                        if bx2 - bx1 < TABLE_MIN_WIDTH:
                            if 'w' in self._resize_handle:
                                bx1 = bx2 - TABLE_MIN_WIDTH
                            else:
                                bx2 = bx1 + TABLE_MIN_WIDTH
                        if by2 - by1 < min_h:
                            if 'n' in self._resize_handle:
                                by1 = by2 - min_h
                            else:
                                by2 = by1 + min_h
                        new_bounds = (bx1, by1, bx2, by2)
                    set_shape_bounds(shape, new_bounds)
                self.document.update_bindings({shape.id})
                self.document.bump_revision()
                self.queue_draw()
        elif self._interaction == 'rotate' and self._rotate_shape_id:
            shape = self.document.get_shape(self._rotate_shape_id)
            if shape is not None:
                cx, cy = self._rotate_center
                angle = math.atan2(wy - cy, wx - cx)
                rotation = self._rotate_initial_rotation + (angle - self._rotate_start_angle)
                if shift:
                    rotation = round(rotation / ROTATE_SNAP_RAD) * ROTATE_SNAP_RAD
                shape.rotation = rotation
                self.document.bump_revision()
                self.queue_draw()
        elif self._interaction == 'endpoint' and self._endpoint_shape_id and self._endpoint_which:
            shape = self.document.get_shape(self._endpoint_shape_id)
            if shape is not None:
                other_binding = (
                    shape.end_binding if self._endpoint_which == 'start' else shape.start_binding
                )
                target = self._find_bindable_shape(wx, wy, exclude_id=other_binding)
                if target is not None:
                    self._endpoint_affected_targets.add(target.id)
                    self._binding_preview_id = target.id
                    anchor = normalized_anchor_for_point(target, wx, wy)
                    if self._endpoint_which == 'start':
                        shape.start_binding = target.id
                        shape.start_anchor = anchor
                    else:
                        shape.end_binding = target.id
                        shape.end_anchor = anchor
                    s_target = self.document.get_shape(shape.start_binding) if shape.start_binding else None
                    e_target = self.document.get_shape(shape.end_binding) if shape.end_binding else None
                    if s_target is not None and e_target is not None:
                        lane_offsets = connector_lane_offsets(self.document.shapes)
                        (nsx, nsy), (nex, ney) = compute_connector_endpoints(
                            s_target,
                            e_target,
                            lane_offset=lane_offsets.get(shape.id, 0.0),
                            start_anchor=shape.start_anchor,
                            end_anchor=shape.end_anchor,
                        )
                        shape.x, shape.y = nsx, nsy
                        shape.width, shape.height = nex - nsx, ney - nsy
                    elif self._endpoint_which == 'start':
                        ex, ey = shape.x + shape.width, shape.y + shape.height
                        nsx, nsy = resolve_anchor_point(target, shape.start_anchor, ex, ey)
                        shape.x, shape.y = nsx, nsy
                        shape.width, shape.height = ex - nsx, ey - nsy
                    else:
                        nsx, nsy = shape.x, shape.y
                        nex, ney = resolve_anchor_point(target, shape.end_anchor, nsx, nsy)
                        shape.width, shape.height = nex - nsx, ney - nsy
                else:
                    self._binding_preview_id = None
                    if self._endpoint_which == 'start':
                        shape.start_binding = None
                        shape.start_anchor = None
                        ex, ey = shape.x + shape.width, shape.y + shape.height
                        if shape.end_binding:
                            e_target = self.document.get_shape(shape.end_binding)
                            if e_target is not None:
                                ex, ey = resolve_anchor_point(e_target, shape.end_anchor, wx, wy)
                        dx, dy = wx - ex, wy - ey
                        if shift:
                            dx, dy = constrain_angle_delta(dx, dy)
                        shape.x, shape.y = ex + dx, ey + dy
                        shape.width, shape.height = -dx, -dy
                    else:
                        shape.end_binding = None
                        shape.end_anchor = None
                        nsx, nsy = shape.x, shape.y
                        if shape.start_binding:
                            s_target = self.document.get_shape(shape.start_binding)
                            if s_target is not None:
                                nsx, nsy = resolve_anchor_point(s_target, shape.start_anchor, wx, wy)
                                shape.x, shape.y = nsx, nsy
                        dx, dy = wx - nsx, wy - nsy
                        if shift:
                            dx, dy = constrain_angle_delta(dx, dy)
                        shape.width, shape.height = dx, dy
                self.document.bump_revision()
                self.queue_draw()
        elif self._interaction == 'bend' and self._bend_shape_id:
            if not self._bend_started:
                dsx, dsy = self._drag_start_screen
                if not is_drag_past_threshold(screen_x - dsx, screen_y - dsy):
                    return
                self._bend_started = True
            shape = self.document.get_shape(self._bend_shape_id)
            if shape is not None:
                offset = project_curve_offset(
                    shape.x,
                    shape.y,
                    shape.x + shape.width,
                    shape.y + shape.height,
                    wx,
                    wy,
                )
                # Snap near zero so straightening an arrow feels effortless
                shape.curve_offset = 0.0 if abs(offset) < 8.0 else offset
                self.document.bump_revision()
                self.queue_draw()
        elif self._interaction == 'marquee':
            rect = normalize_rect(sx, sy, wx, wy)
            self._marquee_rect = rect
            hits = {s.id for s in shapes_in_marquee(self.document.shapes, rect)}
            self.selected_ids = self._marquee_base_selection | hits
            self.queue_draw()

    def _on_drag_end(self, _gesture: Gtk.GestureDrag, _offset_x: float, _offset_y: float) -> None:
        self._suppress_drag_once = False
        interaction = self._interaction
        self._interaction = None
        self._stop_autoscroll()

        if interaction == 'pan':
            self.set_cursor_from_name('grab' if self._space_pressed else self._default_cursor())
        elif interaction == 'erase':
            self._eraser_trail.clear()
            if self._erased_snapshots:
                # Re-insert momentarily and execute one batched DeleteShapesCommand for clean undo
                self.document.apply([
                    CreateShape(shape_id=snap['id'], data=snap)
                    for snap in self._erased_snapshots
                ])
                ids = [snap['id'] for snap in self._erased_snapshots]
                self.history.execute(DeleteShapesCommand(self.document, ids), self.document)
                self._erased_snapshots.clear()
                self._erased_ids.clear()
                self._notify_history_changed()
                self._notify_selection_changed()
            else:
                self.queue_draw()
        elif interaction == 'endpoint' and self._endpoint_shape_id:
            self._binding_preview_id = None
            shape = self.document.get_shape(self._endpoint_shape_id)
            before = dict(self._endpoint_before)
            affected = set(self._endpoint_affected_targets)
            if shape is not None and affected:
                # Snapshot sibling connectors sharing any affected target so undo restores them too
                for cand in self.document.shapes:
                    if (
                        cand.id not in before
                        and cand.type in (ShapeType.ARROW, ShapeType.LINE)
                        and (
                            (cand.start_binding in affected)
                            or (cand.end_binding in affected)
                        )
                    ):
                        before[cand.id] = {
                            'x': cand.x,
                            'y': cand.y,
                            'width': cand.width,
                            'height': cand.height,
                        }
                self.document.update_bindings(affected)
            after: dict[str, dict] = {}
            changed_before: dict[str, dict] = {}
            for sid, b_fields in before.items():
                s = self.document.get_shape(sid)
                if s is None:
                    continue
                a_fields = {k: getattr(s, k) for k in b_fields}
                if a_fields != b_fields:
                    changed_before[sid] = b_fields
                    after[sid] = a_fields
            if after:
                self.history.execute(UpdateFieldsCommand(changed_before, after), self.document)
                self._notify_history_changed()
            self._endpoint_shape_id = None
            self._endpoint_which = None
            self._endpoint_before.clear()
            self._endpoint_affected_targets.clear()
            self._update_hover_cursor(self._pointer_x, self._pointer_y)
            self.queue_draw()
        elif interaction == 'bend' and self._bend_shape_id:
            shape = self.document.get_shape(self._bend_shape_id)
            if shape is not None and shape.curve_offset != self._bend_initial_offset:
                final_offset = shape.curve_offset
                shape.curve_offset = self._bend_initial_offset
                self.document.bump_revision()
                self.history.execute(
                    ChangeCurveCommand(shape.id, self._bend_initial_offset, final_offset),
                    self.document,
                )
                self._notify_history_changed()
            self._bend_shape_id = None
            self._bend_started = False
            self._update_hover_cursor(self._pointer_x, self._pointer_y)
        elif interaction == 'draw' and self._draft_shape is not None:
            self._binding_preview_id = None
            if self._draft_shape.type == ShapeType.FREEHAND and len(self._draft_shape.points) > 2:
                pts, press = simplify_points_with_pressures(
                    self._draft_shape.points,
                    self._draft_shape.pressures,
                    epsilon=0.8,
                )
                self._draft_shape.points = pts
                self._draft_shape.pressures = press
            if self._draft_shape.type == ShapeType.TABLE:
                min_h = table_min_height(self._draft_shape.table_columns)
                if self._draft_shape.is_degenerate():
                    self._draft_shape.width = TABLE_DEFAULT_WIDTH
                    self._draft_shape.height = min_h
                else:
                    x1, y1, x2, y2 = self._draft_shape.normalized_bounds()
                    self._draft_shape.x = x1
                    self._draft_shape.y = y1
                    self._draft_shape.width = max(TABLE_MIN_WIDTH, x2 - x1)
                    self._draft_shape.height = max(min_h, y2 - y1)
            if not self._draft_shape.is_degenerate():
                self.history.execute(AddShapesCommand([self._draft_shape]), self.document)
                self.selected_ids = {self._draft_shape.id}
                if not self.tool_locked and self._draft_shape.type != ShapeType.FREEHAND:
                    self.set_tool(Tool.SELECT)
                self._notify_history_changed()
                self._notify_selection_changed()
            self._draft_shape = None
            self.queue_draw()
        elif interaction == 'marquee':
            self._marquee_rect = None
            self._notify_selection_changed()
        elif interaction in ('move', 'resize', 'rotate'):
            self._snap_guides.clear()
            moved = self._move_started if interaction == 'move' else True
            self._move_started = False
            self._pending_alt_duplicate = False
            if self._alt_duplicated_ids:
                dupes = [s for s in self.document.shapes if s.id in self._alt_duplicated_ids]
                self.document.apply([DeleteShape(shape_id=sid) for sid in self._alt_duplicated_ids])
                self.history.execute(AddShapesCommand(dupes), self.document)
                self._alt_duplicated_ids.clear()
                self._notify_history_changed()
            elif moved:
                if (
                    interaction == 'resize'
                    and self._resize_shape_id
                    and self._resize_initial_font_size is not None
                ):
                    shape = self.document.get_shape(self._resize_shape_id)
                    orig_tf = self._transform_before.get(self._resize_shape_id)
                    if shape is not None and orig_tf is not None:
                        after_tf = ShapeTransform.from_shape(shape)
                        if after_tf != orig_tf or abs(shape.font_size - self._resize_initial_font_size) > 1e-4:
                            before_fields = orig_tf.to_fields()
                            before_fields['font_size'] = self._resize_initial_font_size
                            after_fields = after_tf.to_fields()
                            after_fields['font_size'] = shape.font_size
                            cmd = UpdateFieldsCommand(
                                {shape.id: before_fields},
                                {shape.id: after_fields},
                            )
                            self.history.execute(cmd, self.document)
                            self._notify_history_changed()
                else:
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
            self._resize_initial_font_size = None
            self._rotate_shape_id = None
            self._update_hover_cursor(self._pointer_x, self._pointer_y)

    def _on_scroll(self, controller: Gtk.EventControllerScroll, dx: float, dy: float) -> bool:
        self._cancel_camera_animation()
        state = controller.get_current_event_state()
        primary_mask = Gdk.ModifierType.META_MASK if is_macos() else Gdk.ModifierType.CONTROL_MASK
        if state & primary_mask:
            factor = SCROLL_ZOOM_BASE ** (-dy)
            self.camera.zoom_at(self._pointer_x, self._pointer_y, factor)
        else:
            self.camera.pan_screen(-dx * SCROLL_PAN_SCALE, -dy * SCROLL_PAN_SCALE)
        self._notify_camera_changed()
        return True

    def _on_pinch_begin(self, _gesture: Gtk.GestureZoom, _sequence) -> None:
        self._cancel_camera_animation()
        self._pinch_start_zoom = self.camera.zoom

    def _on_pinch_scale_changed(self, gesture: Gtk.GestureZoom, scale: float) -> None:
        has_center, cx, cy = gesture.get_bounding_box_center()
        if not has_center:
            cx, cy = self._zoom_anchor()
        self.camera.set_zoom_at(cx, cy, self._pinch_start_zoom * scale)
        self._notify_camera_changed()

    def _on_key_pressed(self, _controller, keyval: int, _keycode: int, state: Gdk.ModifierType) -> bool:
        if keyval in (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R):
            self._shift_pressed = True
            return False
        primary_keys = (
            (Gdk.KEY_Meta_L, Gdk.KEY_Meta_R, Gdk.KEY_Super_L, Gdk.KEY_Super_R)
            if is_macos()
            else (Gdk.KEY_Control_L, Gdk.KEY_Control_R)
        )
        if keyval in primary_keys:
            self._ctrl_pressed = True
            return False

        if keyval == Gdk.KEY_space and not self._space_pressed:
            self._space_pressed = True
            if self._interaction is None:
                self.set_cursor_from_name('grab')
            return True

        primary_mask = Gdk.ModifierType.META_MASK if is_macos() else Gdk.ModifierType.CONTROL_MASK
        ctrl = bool(state & primary_mask)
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
            if keyval in (Gdk.KEY_1, Gdk.KEY_KP_1):
                self.zoom_to_fit()
                return True
            if keyval in (Gdk.KEY_2, Gdk.KEY_KP_2):
                self.zoom_to_selection()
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
            if keyval in (Gdk.KEY_g, Gdk.KEY_G):
                self.ungroup_selected() if shift else self.group_selected()
                return True
            if keyval in (Gdk.KEY_l, Gdk.KEY_L) and shift:
                self.toggle_lock_selected()
                return True
            if keyval in (Gdk.KEY_bracketright, Gdk.KEY_braceright):
                self._reorder_selected('front' if (shift or keyval == Gdk.KEY_braceright) else 'forward')
                return True
            if keyval in (Gdk.KEY_bracketleft, Gdk.KEY_braceleft):
                self._reorder_selected('back' if (shift or keyval == Gdk.KEY_braceleft) else 'backward')
                return True
            return False

        if keyval == Gdk.KEY_Escape:
            if self.cancel_active_gesture():
                return True
            self.clear_selection()
            self.set_tool(Tool.SELECT)
            self.emit('escape-pressed')
            return True
        if keyval in (Gdk.KEY_Delete, Gdk.KEY_BackSpace):
            self.delete_selected()
            return True
        if keyval in (Gdk.KEY_exclam,):
            self.zoom_to_fit()
            return True
        if keyval in (Gdk.KEY_at,):
            self.zoom_to_selection()
            return True
        if keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self.toggle_tool_lock()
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
            Gdk.KEY_b: Tool.CYLINDER,
            Gdk.KEY_g: Tool.TABLE,
            Gdk.KEY_l: Tool.LINE,
            Gdk.KEY_a: Tool.ARROW,
            Gdk.KEY_p: Tool.FREEHAND,
            Gdk.KEY_h: Tool.HIGHLIGHTER,
            Gdk.KEY_t: Tool.TEXT,
            Gdk.KEY_f: Tool.FRAME,
            Gdk.KEY_n: Tool.NOTE,
            Gdk.KEY_x: Tool.ERASER,
        }
        tool = tool_keys.get(keyval)
        if tool is not None:
            self.set_tool(tool)
            return True

        return False

    def _on_key_released(self, _controller, keyval: int, _keycode: int, _state: Gdk.ModifierType) -> None:
        if keyval in (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R):
            self._shift_pressed = False
        if keyval in (Gdk.KEY_Control_L, Gdk.KEY_Control_R):
            self._ctrl_pressed = False
        if keyval == Gdk.KEY_space:
            self._space_pressed = False
            if self._interaction is None:
                self.set_cursor_from_name(self._default_cursor())

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width = self.get_width()
        height = self.get_height()
        if width <= 0 or height <= 0:
            return

        w_f = float(width)
        h_f = float(height)
        dark = self._style_manager.get_dark()
        accent = self._style_manager.get_accent_color_rgba()
        accent_rgba = (accent.red, accent.green, accent.blue, accent.alpha) if accent is not None else None
        device_scale = float(max(1, self.get_scale_factor()))
        cam = self.camera
        editing_id = self.editing_shape_id
        assets = self.assets or None
        cr_rad = self.corner_radius

        rect = Graphene.Rect()
        rect.init(0.0, 0.0, w_f, h_f)

        # 1. Background / adaptive grid / optional page frame
        bg_cr = snapshot.append_cairo(rect)
        draw_grid(
            bg_cr,
            cam,
            w_f,
            h_f,
            dark=dark,
            background_style=self.background_style,
            show_origin_axes=self.show_origin_axes,
            page_mode=self.page_mode,
            page_preset=self.page_preset,
        )

        # 2. Spatial-grid culling + single-pass layer bucketing, binding preview & selection lookup
        visible = cam.visible_world_rect(w_f, h_f)
        shapes = self.document.shapes
        frames: list[Shape] = []
        highlighters: list[Shape] = []
        normal: list[Shape] = []
        binding_preview_shape: Shape | None = None
        selected_shapes: list[Shape] = []
        sel_ids = self.selected_ids or None
        bp_id = self._binding_preview_id
        if bp_id:
            binding_preview_shape = self.document.get_shape(bp_id)
        if sel_ids:
            selected_shapes = [s for s in shapes if s.id in sel_ids]

        if len(shapes) >= 64:
            self._spatial_grid.ensure_indexed(
                shapes,
                revision=self.document.revision,
                doc_key=self.document.uid,
            )
            candidate_iter = (shapes[i] for i in self._spatial_grid.query_indices(visible))
        else:
            candidate_iter = iter(shapes)
        for shape in candidate_iter:
            if not shape.intersects_rect(visible):
                continue
            if shape.type == ShapeType.FRAME:
                frames.append(shape)
            elif shape.is_highlighter:
                highlighters.append(shape)
            else:
                normal.append(shape)

        # 3. GPU-accelerated Gdk.MemoryTexture quads in exact z-order.
        # Cairo fallbacks (editing shape, frames, oversized shapes) always run in
        # plain screen space with explicit scale/translate so GSK never misaligns them.
        if frames or highlighters or normal:
            self._render_cache.begin_frame(rebuild_budget=20)
            px_scale = max(cam.zoom * device_scale, 1e-6)
            snap_cx = round(cam.x * px_scale) / px_scale
            snap_cy = round(cam.y * px_scale) / px_scale
            origin_pt = Graphene.Point()
            origin_pt.init(-snap_cx, -snap_cy)
            tex_open = False
            fallback_cr = None

            def _ensure_tex() -> None:
                nonlocal tex_open, fallback_cr
                if fallback_cr is not None:
                    fallback_cr.restore()
                    fallback_cr = None
                if not tex_open:
                    snapshot.save()
                    snapshot.scale(cam.zoom, cam.zoom)
                    snapshot.translate(origin_pt)
                    tex_open = True

            def _ensure_fallback():
                nonlocal tex_open, fallback_cr
                if tex_open:
                    snapshot.restore()
                    tex_open = False
                if fallback_cr is None:
                    fallback_cr = snapshot.append_cairo(rect)
                    fallback_cr.save()
                    fallback_cr.scale(cam.zoom, cam.zoom)
                    fallback_cr.translate(-cam.x, -cam.y)
                return fallback_cr

            def _emit_shapes(batch: list[Shape]) -> None:
                for shape in batch:
                    if editing_id and shape.id == editing_id:
                        cr = _ensure_fallback()
                        draw_shape(
                            cr,
                            shape,
                            dark=dark,
                            assets=assets,
                            skip_text=True,
                            label_cutout_text=self._live_edit_text if self._live_edit_text is not None else '',
                            corner_radius=cr_rad,
                        )
                        continue
                    tex, ox, oy, tw, th = self._render_cache.get_texture_entry(
                        shape,
                        dark=dark,
                        assets=assets,
                        corner_radius=cr_rad,
                        zoom=cam.zoom,
                        device_scale=device_scale,
                    )
                    if tex is not None:
                        _ensure_tex()
                        trect = Graphene.Rect()
                        trect.init(ox, oy, tw, th)
                        snapshot.append_texture(tex, trect)
                    else:
                        cr = _ensure_fallback()
                        self._render_cache.draw_cached(
                            cr,
                            shape,
                            dark=dark,
                            assets=assets,
                            corner_radius=cr_rad,
                            zoom=cam.zoom,
                            device_scale=device_scale,
                        )

            _emit_shapes(frames)
            _emit_shapes(highlighters)
            _emit_shapes(normal)
            if fallback_cr is not None:
                fallback_cr.restore()
            if tex_open:
                snapshot.restore()
            if self._render_cache.needs_more_frames:
                self.queue_draw()

        # 4. Crisp vector overlays (draft shape, selection handles, snap guides, eraser trail)
        if (
            binding_preview_shape is not None
            or self._draft_shape is not None
            or self._snap_guides
            or self._eraser_trail
            or selected_shapes
            or self._marquee_rect is not None
        ):
            ov_cr = snapshot.append_cairo(rect)
            ov_cr.save()
            ov_cr.scale(cam.zoom, cam.zoom)
            ov_cr.translate(-cam.x, -cam.y)
            if binding_preview_shape is not None:
                draw_binding_preview(ov_cr, cam, binding_preview_shape, accent_rgba=accent_rgba)
            if self._draft_shape is not None:
                draw_shape(ov_cr, self._draft_shape, dark=dark, alpha_multiplier=0.75, corner_radius=cr_rad)
            if self._snap_guides:
                draw_snap_guides(ov_cr, cam, self._snap_guides)
            if self._eraser_trail:
                draw_eraser_trail(ov_cr, cam, self._eraser_trail)
            if selected_shapes or self._marquee_rect is not None:
                draw_selection_overlay(
                    ov_cr,
                    cam,
                    selected_shapes,
                    marquee_rect=self._marquee_rect,
                    dark=dark,
                    accent_rgba=accent_rgba,
                    editing_shape_id=editing_id,
                    editing_table_row=self.editing_table_row,
                )
            ov_cr.restore()
