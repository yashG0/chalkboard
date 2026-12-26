# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent camera model for world/screen coordinate transforms."""

from dataclasses import dataclass

from .math import clamp

MIN_ZOOM = 0.1
MAX_ZOOM = 10.0


@dataclass
class Camera:
    """2D orthographic camera mapping between world and screen coordinates.

    Screen coordinates are derived as:
        screen_x = (world_x - camera.x) * camera.zoom
        screen_y = (world_y - camera.y) * camera.zoom
    """

    x: float = 0.0
    y: float = 0.0
    zoom: float = 1.0
    min_zoom: float = MIN_ZOOM
    max_zoom: float = MAX_ZOOM

    def __post_init__(self) -> None:
        if self.min_zoom <= 0 or self.max_zoom < self.min_zoom:
            raise ValueError('invalid zoom limits')
        self.zoom = clamp(self.zoom, self.min_zoom, self.max_zoom)

    def world_to_screen(self, wx: float, wy: float) -> tuple[float, float]:
        """Convert world coordinates to screen pixel coordinates."""
        return (
            (wx - self.x) * self.zoom,
            (wy - self.y) * self.zoom,
        )

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        """Convert screen pixel coordinates to world coordinates."""
        return (
            sx / self.zoom + self.x,
            sy / self.zoom + self.y,
        )

    def pan_screen(self, dx: float, dy: float) -> None:
        """Pan the camera by a screen-space drag delta ``(dx, dy)``."""
        self.x -= dx / self.zoom
        self.y -= dy / self.zoom

    def pan_world(self, dx: float, dy: float) -> None:
        """Shift the camera origin by a world-space delta ``(dx, dy)``."""
        self.x += dx
        self.y += dy

    def zoom_at(self, screen_x: float, screen_y: float, factor: float) -> None:
        """Multiply zoom by ``factor`` while keeping the point under cursor fixed."""
        if factor <= 0:
            raise ValueError('zoom factor must be positive')
        self.set_zoom_at(screen_x, screen_y, self.zoom * factor)

    def set_zoom_at(self, screen_x: float, screen_y: float, target_zoom: float) -> None:
        """Set zoom (clamped to limits) while keeping the point under cursor fixed."""
        world_x, world_y = self.screen_to_world(screen_x, screen_y)
        self.zoom = clamp(target_zoom, self.min_zoom, self.max_zoom)
        self.x = world_x - screen_x / self.zoom
        self.y = world_y - screen_y / self.zoom

    def center_on(
        self,
        world_x: float,
        world_y: float,
        viewport_width: float,
        viewport_height: float,
    ) -> None:
        """Center the viewport on ``(world_x, world_y)``."""
        self.x = world_x - (viewport_width / 2.0) / self.zoom
        self.y = world_y - (viewport_height / 2.0) / self.zoom

    def visible_world_rect(
        self,
        viewport_width: float,
        viewport_height: float,
    ) -> tuple[float, float, float, float]:
        """Return ``(left, top, right, bottom)`` of the visible world bounds."""
        left, top = self.screen_to_world(0.0, 0.0)
        right, bottom = self.screen_to_world(viewport_width, viewport_height)
        return (left, top, right, bottom)

    def reset(self) -> None:
        """Reset camera position and zoom to defaults."""
        self.x = 0.0
        self.y = 0.0
        self.zoom = clamp(1.0, self.min_zoom, self.max_zoom)
