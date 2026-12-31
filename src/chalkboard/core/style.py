# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent shape styling and color parsing."""

from dataclasses import dataclass
from enum import StrEnum

from .math import clamp

DEFAULT_STROKE = '#222222'
DEFAULT_DARK_STROKE_HEX = '#f0f0f2'
DEFAULT_LIGHT_STROKE_HEXES = frozenset({'#222222', '#222', '#1e1e1e', '#000000', '#000'})

# Shared visual theme tokens (single source of truth for Cairo, SVG & overlay)
CANVAS_BG_LIGHT_HEX = '#fafafa'
CANVAS_BG_DARK_HEX = '#1e1e20'
CANVAS_BG_LIGHT_RGB = (0.980, 0.980, 0.984)
CANVAS_BG_DARK_RGB = (0.118, 0.118, 0.125)
FALLBACK_ACCENT_RGBA = (0.208, 0.518, 0.894, 1.0)  # Adwaita blue #3584e4
DEFAULT_NOTE_FILL_HEX = '#fff3a0'
DEFAULT_NOTE_STROKE_HEX = '#b8a232'
DEFAULT_NOTE_TEXT_HEX = '#242426'

# Optional visual page/frame mode presets (centered at world origin)
PAGE_PRESETS: dict[str, tuple[str, float, float]] = {
    'slide_16_9': ('16:9 Slide (1280×720)', 1280.0, 720.0),
    'a4_landscape': ('A4 Landscape (1123×794)', 1123.0, 794.0),
    'a4_portrait': ('A4 Portrait (794×1123)', 794.0, 1123.0),
    'square': ('Square (1080×1080)', 1080.0, 1080.0),
}
VALID_PAGE_PRESETS = tuple(PAGE_PRESETS.keys())
DEFAULT_PAGE_PRESET = 'slide_16_9'


def page_bounds(preset: str) -> tuple[float, float, float, float]:
    """Return ``(min_x, min_y, max_x, max_y)`` centered at origin for ``preset``."""
    _label, w, h = PAGE_PRESETS.get(preset, PAGE_PRESETS[DEFAULT_PAGE_PRESET])
    return (-w / 2.0, -h / 2.0, w / 2.0, h / 2.0)
DEFAULT_FILL = 'transparent'
DEFAULT_STROKE_WIDTH = 2.0
DEFAULT_OPACITY = 1.0
DEFAULT_FONT_FAMILY = 'draw'
DEFAULT_FONT_SIZE = 18.0

FONT_FAMILIES: tuple[tuple[str, str], ...] = (
    ('draw', 'Draw'),
    ('sans', 'Sans'),
    ('mono', 'Mono'),
)
FONT_FAMILY_TO_PANGO: dict[str, str] = {
    'sans': 'Sans',
    'draw': 'Shantell Sans Informal',
    'mono': 'Monospace',
}
FONT_FAMILY_TO_CSS: dict[str, str] = {
    'sans': 'sans-serif',
    'draw': '"Shantell Sans Informal", "Shantell Sans", "Caveat", cursive',
    'mono': 'monospace',
}
LEGACY_FONT_ALIASES: dict[str, str] = {
    'serif': 'draw',
}
TEXT_SIZE_PRESETS: tuple[tuple[str, float], ...] = (
    ('S', 14.0),
    ('M', 18.0),
    ('L', 24.0),
    ('XL', 32.0),
)
TEXT_ALIGNMENTS: tuple[str, ...] = ('left', 'center', 'right')


def normalize_font_family(value: str | None) -> str:
    """Normalize a font family key to ``'sans'``, ``'draw'``, or ``'mono'``.

    Legacy ``'serif'`` values map to ``'draw'`` for backward compatibility.
    """
    if isinstance(value, str):
        key = value.strip().lower()
        key = LEGACY_FONT_ALIASES.get(key, key)
        if key in FONT_FAMILY_TO_PANGO:
            return key
    return DEFAULT_FONT_FAMILY


def normalize_text_align(value: str | None) -> str | None:
    """Normalize an explicit horizontal text alignment, or return ``None``."""
    if isinstance(value, str):
        key = value.strip().lower()
        if key in TEXT_ALIGNMENTS:
            return key
    return None


def effective_text_align(shape_type: str, text_align: str | None) -> str:
    """Return effective horizontal text alignment for ``shape_type``."""
    norm = normalize_text_align(text_align)
    if norm is not None:
        return norm
    key = getattr(shape_type, 'value', shape_type)
    return 'left' if key == 'text' else 'center'


def match_size_preset(font_size: float) -> str | None:
    """Return ``'S'|'M'|'L'|'XL'`` when ``font_size`` matches a preset, else ``None``."""
    for label, preset_size in TEXT_SIZE_PRESETS:
        if abs(font_size - preset_size) < 1e-3:
            return label
    return None


def compute_active_choice(values: list[str | None]) -> str | None:
    """Return the shared value when all items agree, else ``None``."""
    if not values:
        return None
    first = values[0]
    if all(v == first for v in values):
        return first
    return None

# Cohesive GNOME / whiteboard color palettes
STROKE_PALETTE = (
    ('#222222', 'Ink'),
    ('#3584e4', 'Blue'),
    ('#2ec27e', 'Green'),
    ('#e5a50a', 'Amber'),
    ('#e01b24', 'Red'),
    ('#9141ac', 'Purple'),
)

FILL_PALETTE = (
    ('transparent', 'None'),
    ('#ffffff', 'White'),
    ('#99c1f1', 'Soft Blue'),
    ('#8ff0a4', 'Soft Green'),
    ('#fff3a0', 'Soft Yellow'),
    ('#f66151', 'Soft Red'),
)


class StrokeStyle(StrEnum):
    """Supported stroke dash patterns."""

    SOLID = 'solid'
    DASHED = 'dashed'
    DOTTED = 'dotted'


def parse_hex_color(color: str | None) -> tuple[float, float, float, float] | None:
    """Parse a hex color string into normalized ``(r, g, b, a)`` floats.

    Returns ``None`` for ``None`` or ``'transparent'``.
    Supports ``#RGB``, ``#RGBA``, ``#RRGGBB``, and ``#RRGGBBAA``.
    """
    if color is None:
        return None
    value = color.strip().lower()
    if not value or value == 'transparent':
        return None
    if not value.startswith('#'):
        raise ValueError(f'unsupported color format: {color!r}')

    hex_part = value[1:]
    if len(hex_part) == 3:
        r, g, b = (int(c * 2, 16) / 255.0 for c in hex_part)
        return (r, g, b, 1.0)
    if len(hex_part) == 4:
        r, g, b, a = (int(c * 2, 16) / 255.0 for c in hex_part)
        return (r, g, b, a)
    if len(hex_part) == 6:
        r = int(hex_part[0:2], 16) / 255.0
        g = int(hex_part[2:4], 16) / 255.0
        b = int(hex_part[4:6], 16) / 255.0
        return (r, g, b, 1.0)
    if len(hex_part) == 8:
        r = int(hex_part[0:2], 16) / 255.0
        g = int(hex_part[2:4], 16) / 255.0
        b = int(hex_part[4:6], 16) / 255.0
        a = int(hex_part[6:8], 16) / 255.0
        return (r, g, b, a)

    raise ValueError(f'invalid hex color length: {color!r}')


@dataclass
class Style:
    """Visual styling attributes for a shape."""

    stroke: str = DEFAULT_STROKE
    fill: str = DEFAULT_FILL
    stroke_width: float = DEFAULT_STROKE_WIDTH
    opacity: float = DEFAULT_OPACITY
    stroke_style: StrokeStyle = StrokeStyle.SOLID
    rough: bool = False

    def __post_init__(self) -> None:
        self.stroke_width = max(0.0, float(self.stroke_width))
        self.opacity = clamp(float(self.opacity), 0.0, 1.0)
        self.stroke_style = StrokeStyle(self.stroke_style)
        self.rough = bool(self.rough)

    def copy(self) -> 'Style':
        """Return a shallow copy of this style."""
        return Style(
            stroke=self.stroke,
            fill=self.fill,
            stroke_width=self.stroke_width,
            opacity=self.opacity,
            stroke_style=self.stroke_style,
            rough=self.rough,
        )

    def to_dict(self) -> dict:
        data = {
            'stroke': self.stroke,
            'fill': self.fill,
            'stroke_width': self.stroke_width,
            'opacity': self.opacity,
            'stroke_style': self.stroke_style.value,
        }
        if self.rough:
            data['rough'] = True
        return data

    @classmethod
    def from_dict(cls, data: dict) -> 'Style':
        return cls(
            stroke=data.get('stroke', DEFAULT_STROKE),
            fill=data.get('fill', DEFAULT_FILL),
            stroke_width=data.get('stroke_width', DEFAULT_STROKE_WIDTH),
            opacity=data.get('opacity', DEFAULT_OPACITY),
            stroke_style=data.get('stroke_style', StrokeStyle.SOLID),
            rough=bool(data.get('rough', False)),
        )


def resolve_swatch_color(color: str, dark: bool) -> str:
    """Return the visual hex color a swatch actually draws in light/dark mode."""
    low = color.strip().lower()
    if dark and low in DEFAULT_LIGHT_STROKE_HEXES:
        return DEFAULT_DARK_STROKE_HEX
    if not dark and low == DEFAULT_DARK_STROKE_HEX.lower():
        return DEFAULT_STROKE
    return color


def compute_active_swatch(values: list[str], fallback: str) -> str | None:
    """Return the shared normalized color to ring, or ``None`` if selection differs."""
    if not values:
        return fallback.strip().lower()
    normalized = {v.strip().lower() for v in values}
    if len(normalized) == 1:
        return next(iter(normalized))
    return None


@dataclass(frozen=True)
class InspectorSections:
    """Which inspector sections should be visible for the current context."""

    stroke: bool = False
    fill: bool = False
    stroke_width: bool = False
    stroke_style: bool = False
    rough: bool = False
    text_options: bool = False
    table: bool = False
    opacity: bool = False
    layers: bool = False
    align: bool = False
    distribute: bool = False

    @property
    def visible(self) -> bool:
        return (
            self.stroke
            or self.fill
            or self.stroke_width
            or self.stroke_style
            or self.rough
            or self.text_options
            or self.table
            or self.opacity
            or self.layers
            or self.align
            or self.distribute
        )


_TOOL_CAPABILITIES: dict[str, tuple[bool, bool, bool, bool, bool]] = {
    # tool: (stroke, fill, stroke_width, stroke_style, rough)
    'rectangle': (True, True, True, True, True),
    'ellipse': (True, True, True, True, True),
    'diamond': (True, True, True, True, True),
    'cylinder': (True, True, True, True, True),
    'table': (True, True, True, True, True),
    'line': (True, False, True, True, True),
    'arrow': (True, False, True, True, True),
    'freehand': (True, False, True, True, False),
    'highlighter': (True, False, True, False, False),
    'text': (True, False, False, False, False),
    'note': (False, True, False, False, False),
}

_SHAPE_CAPABILITIES: dict[str, tuple[bool, bool, bool, bool, bool]] = {
    # ShapeType.value: (stroke, fill, stroke_width, stroke_style, rough)
    'rectangle': (True, True, True, True, True),
    'ellipse': (True, True, True, True, True),
    'diamond': (True, True, True, True, True),
    'cylinder': (True, True, True, True, True),
    'table': (True, True, True, True, True),
    'line': (True, False, True, True, True),
    'arrow': (True, False, True, True, True),
    'freehand': (True, False, True, True, False),
    'text': (True, False, False, False, False),
    'note': (False, True, False, False, False),
    'frame': (False, False, False, False, False),
    'image': (False, False, False, False, False),
}


def compute_inspector_sections(
    active_tool: str,
    selected_types: list[str],
    *,
    has_text: bool = False,
    editing: bool = False,
    force_open: bool = False,
) -> InspectorSections:
    """Compute which inspector sections apply for ``active_tool`` and ``selected_types``."""
    count = len(selected_types)
    if count == 0:
        caps = _TOOL_CAPABILITIES.get(active_tool)
        if caps is None:
            if force_open:
                return InspectorSections(
                    stroke=True,
                    fill=True,
                    stroke_width=True,
                    stroke_style=True,
                    rough=True,
                    text_options=editing,
                )
            return InspectorSections(text_options=editing)
        stroke, fill, width, s_style, rough = caps
        return InspectorSections(
            stroke=stroke,
            fill=fill,
            stroke_width=width,
            stroke_style=s_style,
            rough=rough,
            text_options=editing or active_tool == 'text',
        )

    stroke = fill = width = s_style = rough = False
    has_text_shape = False
    for stype in selected_types:
        key = getattr(stype, 'value', stype)
        if key == 'text':
            has_text_shape = True
        c_stroke, c_fill, c_width, c_style, c_rough = _SHAPE_CAPABILITIES.get(
            key, (False, False, False, False, False)
        )
        stroke = stroke or c_stroke
        fill = fill or c_fill
        width = width or c_width
        s_style = s_style or c_style
        rough = rough or c_rough

    return InspectorSections(
        stroke=stroke,
        fill=fill,
        stroke_width=width,
        stroke_style=s_style,
        rough=rough,
        text_options=editing or has_text_shape or has_text,
        table=(count == 1 and getattr(selected_types[0], 'value', selected_types[0]) == 'table'),
        opacity=True,
        layers=True,
        align=count >= 2,
        distribute=count >= 3,
    )


def clamp_inspector_position(
    x: float,
    y: float,
    panel_w: float,
    panel_h: float,
    viewport_w: float,
    viewport_h: float,
    *,
    margin: float = 14.0,
    bottom_reserve: float = 74.0,
) -> tuple[int, int]:
    """Clamp floating inspector coordinates inside the visible canvas bounds."""
    if viewport_w <= 0.0 or viewport_h <= 0.0:
        return max(int(margin), int(round(x))), max(int(margin), int(round(y)))
    max_x = max(margin, viewport_w - max(0.0, panel_w) - margin)
    max_y = max(margin, viewport_h - max(0.0, panel_h) - bottom_reserve)
    cx = min(max(margin, x), max_x)
    cy = min(max(margin, y), max_y)
    return int(round(cx)), int(round(cy))
