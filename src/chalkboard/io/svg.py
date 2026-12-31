# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent SVG document exporter."""

import base64
import math
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from ..canvas.renderer import measure_text_shape_size, wrap_text_lines_pango
from ..core.document import Document
from ..core.freehand import smooth_midpoint_curves
from ..core.geometry import arrow_control_point, arrow_midpoint, shape_center
from ..core.interaction import SHAPE_TEXT_PADDING, shape_text_font_size
from ..core.shape import (
    TABLE_DEFAULT_TITLE,
    TABLE_HEADER_H,
    TABLE_ROW_H,
    Shape,
    ShapeType,
)
from ..core.style import (
    CANVAS_BG_DARK_HEX,
    CANVAS_BG_LIGHT_HEX,
    DEFAULT_DARK_STROKE_HEX,
    DEFAULT_LIGHT_STROKE_HEXES,
    DEFAULT_NOTE_FILL_HEX,
    DEFAULT_NOTE_TEXT_HEX,
    FONT_FAMILY_TO_CSS,
    StrokeStyle,
    effective_text_align,
    normalize_font_family,
)
from .json import atomic_write_bytes


def _svg_text_anchor(align: str) -> str:
    if align == 'left':
        return 'start'
    if align == 'right':
        return 'end'
    return 'middle'


def _svg_font_family(font_family: str) -> str:
    return FONT_FAMILY_TO_CSS.get(normalize_font_family(font_family), 'sans-serif')


def _svg_box_text(
    shape: Shape,
    x1: float,
    y1: float,
    w: float,
    h: float,
    fill_color: str,
    op_attr: str,
    tf_attr: str,
) -> str:
    pad = SHAPE_TEXT_PADDING
    max_w = max(20.0, w - pad * 2.0)
    fs = shape_text_font_size(shape)
    align = effective_text_align(shape.type.value, shape.text_align)
    family = _svg_font_family(shape.font_family)
    anchor = _svg_text_anchor(align)
    lines = wrap_text_lines_pango(shape.text, max_w, fs, shape.font_family, align) or ['']
    line_h = fs * (96.0 / 72.0) * 1.25
    cy = y1 + h / 2.0
    start_y = cy - ((len(lines) - 1) * line_h) / 2.0 + fs * 0.45
    if align == 'left':
        tx = x1 + pad
    elif align == 'right':
        tx = x1 + w - pad
    else:
        tx = x1 + w / 2.0
    tspans = ''.join(
        f'<tspan x="{tx:.2f}" dy="{"0" if idx == 0 else f"{line_h:.2f}"}">{escape(line)}</tspan>'
        for idx, line in enumerate(lines)
    )
    return (
        f'\n  <text x="{tx:.2f}" y="{start_y:.2f}" text-anchor="{anchor}"'
        f' fill={quoteattr(fill_color)} font-family={quoteattr(family)}'
        f' font-size="{fs:.2f}pt"{op_attr}{tf_attr}>{tspans}</text>'
    )

DEFAULT_EXPORT_PADDING = 24.0
_DEFAULT_LIGHT_BG = CANVAS_BG_LIGHT_HEX
_DEFAULT_DARK_BG = CANVAS_BG_DARK_HEX
_DEFAULT_DARK_STROKE = DEFAULT_DARK_STROKE_HEX
_DEFAULT_LIGHT_HEX = DEFAULT_LIGHT_STROKE_HEXES


def compute_export_bounds(
    shapes: list[Shape],
    padding: float = DEFAULT_EXPORT_PADDING,
) -> tuple[float, float, float, float]:
    """Return ``(min_x, min_y, max_x, max_y)`` enclosing all shapes with padding."""
    if not shapes:
        return (0.0, 0.0, 800.0, 600.0)
    boxes = [s.bounding_box() for s in shapes]
    return (
        min(b[0] for b in boxes) - padding,
        min(b[1] for b in boxes) - padding,
        max(b[2] for b in boxes) + padding,
        max(b[3] for b in boxes) + padding,
    )


def _stroke_color(color: str | None, dark: bool) -> str:
    if not color or color.strip().lower() == 'transparent':
        return 'none'
    low = color.strip().lower()
    if dark and low in _DEFAULT_LIGHT_HEX:
        return _DEFAULT_DARK_STROKE
    if not dark and low == _DEFAULT_DARK_STROKE.lower():
        return '#222222'
    return color


def _fill_color(color: str | None) -> str:
    if not color or color.strip().lower() == 'transparent':
        return 'none'
    return color


def _dasharray_attr(stroke_style: StrokeStyle, stroke_width: float) -> str:
    w = max(1.0, stroke_width)
    if stroke_style == StrokeStyle.DASHED:
        return f' stroke-dasharray="{w * 4.0:.2f} {w * 2.5:.2f}"'
    if stroke_style == StrokeStyle.DOTTED:
        return f' stroke-dasharray="0.01 {w * 2.2:.2f}"'
    return ''


def _transform_attr(shape: Shape) -> str:
    if shape.rotation == 0.0:
        return ''
    cx, cy = shape_center(shape)
    deg = math.degrees(shape.rotation)
    return f' transform="rotate({deg:.3f} {cx:.2f} {cy:.2f})"'


def _arrowhead_svg(
    tip_x: float,
    tip_y: float,
    from_x: float,
    from_y: float,
    stroke: str,
    stroke_width: float,
    opacity: float,
) -> str:
    angle = math.atan2(tip_y - from_y, tip_x - from_x)
    length = max(10.0, stroke_width * 4.2)
    spread = math.radians(27.0)
    ax = tip_x - length * math.cos(angle - spread)
    ay = tip_y - length * math.sin(angle - spread)
    bx = tip_x - length * math.cos(angle + spread)
    by = tip_y - length * math.sin(angle + spread)
    op = f' opacity="{opacity:.3f}"' if opacity < 1.0 else ''
    return (
        f'  <polyline points="{ax:.2f},{ay:.2f} {tip_x:.2f},{tip_y:.2f} {bx:.2f},{by:.2f}"'
        f' fill="none" stroke={quoteattr(stroke)} stroke-width="{stroke_width:.2f}"'
        f' stroke-linecap="round" stroke-linejoin="round"{op} />'
    )


def _shape_to_svg(
    shape: Shape,
    *,
    dark: bool = False,
    transparent: bool = False,
    assets: dict[str, bytes] | None = None,
    corner_radius: float = 8.0,
) -> str:
    stroke = _stroke_color(shape.style.stroke, dark)
    fill = _fill_color(shape.style.fill)
    sw = shape.style.stroke_width
    opacity = shape.style.opacity
    op_attr = f' opacity="{opacity:.3f}"' if opacity < 1.0 else ''
    dash_attr = _dasharray_attr(shape.style.stroke_style, sw)
    tf_attr = _transform_attr(shape)

    if shape.type in (ShapeType.LINE, ShapeType.ARROW):
        x1, y1 = shape.x, shape.y
        x2, y2 = shape.x + shape.width, shape.y + shape.height
        parts = []
        if shape.curve_offset != 0.0:
            cx, cy = arrow_control_point(x1, y1, x2, y2, shape.curve_offset)
            parts.append(
                f'  <path d="M {x1:.2f} {y1:.2f} Q {cx:.2f} {cy:.2f} {x2:.2f} {y2:.2f}"'
                f' fill="none" stroke={quoteattr(stroke)} stroke-width="{sw:.2f}"'
                f' stroke-linecap="round"{dash_attr}{op_attr}{tf_attr} />'
            )
            from_end = (cx, cy)
            from_start = (cx, cy)
        else:
            parts.append(
                f'  <line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}"'
                f' stroke={quoteattr(stroke)} stroke-width="{sw:.2f}"'
                f' stroke-linecap="round"{dash_attr}{op_attr}{tf_attr} />'
            )
            from_end = (x1, y1)
            from_start = (x2, y2)
        if shape.end_arrow == 'arrow':
            parts.append(_arrowhead_svg(x2, y2, from_end[0], from_end[1], stroke, sw, opacity))
        if shape.start_arrow == 'arrow':
            parts.append(_arrowhead_svg(x1, y1, from_start[0], from_start[1], stroke, sw, opacity))
        if shape.text:
            mx, my = arrow_midpoint(x1, y1, x2, y2, shape.curve_offset)
            fs = shape_text_font_size(shape)
            family = _svg_font_family(shape.font_family)
            lines = shape.text.split('\n')
            tw, th = measure_text_shape_size(shape.text, fs, shape.font_family)
            line_h = th / max(1, len(lines))
            pill_w = tw + 14.0
            pill_h = th + 6.0
            if not transparent:
                bg = _DEFAULT_DARK_BG if dark else _DEFAULT_LIGHT_BG
                parts.append(
                    f'  <rect x="{mx - pill_w / 2.0:.2f}" y="{my - pill_h / 2.0:.2f}"'
                    f' width="{pill_w:.2f}" height="{pill_h:.2f}" rx="6" ry="6"'
                    f' fill="{bg}"{op_attr} />'
                )
            start_y = my - ((len(lines) - 1) * line_h) / 2.0 + fs * 0.45
            tspans = ''.join(
                f'<tspan x="{mx:.2f}" dy="{"0" if idx == 0 else f"{line_h:.2f}"}">{escape(line)}</tspan>'
                for idx, line in enumerate(lines)
            )
            parts.append(
                f'  <text x="{mx:.2f}" y="{start_y:.2f}" text-anchor="middle"'
                f' fill={quoteattr(stroke)} font-family={quoteattr(family)}'
                f' font-size="{fs:.2f}pt"{op_attr}>{tspans}</text>'
            )
        return '\n'.join(parts)

    if shape.type == ShapeType.FREEHAND:
        pts = shape.world_points()
        if len(pts) < 2:
            return ''
        d_parts = [f'M {pts[0][0]:.2f} {pts[0][1]:.2f}']
        for (cx, cy), (ex, ey) in smooth_midpoint_curves(pts):
            d_parts.append(f'Q {cx:.2f} {cy:.2f} {ex:.2f} {ey:.2f}')
        d = ' '.join(d_parts)
        hl_sw = max(14.0, sw * 5.0) if shape.is_highlighter else sw
        hl_op = opacity * 0.38 if shape.is_highlighter else opacity
        hl_op_attr = f' opacity="{hl_op:.3f}"' if hl_op < 1.0 else ''
        hl_dash = '' if shape.is_highlighter else dash_attr
        return (
            f'  <path d="{d}" fill="none" stroke={quoteattr(stroke)}'
            f' stroke-width="{hl_sw:.2f}" stroke-linecap="round" stroke-linejoin="round"'
            f'{hl_dash}{hl_op_attr}{tf_attr} />'
        )

    if shape.type == ShapeType.TEXT:
        if not shape.text:
            return ''
        lines = shape.text.splitlines()
        align = effective_text_align(shape.type.value, shape.text_align)
        anchor = _svg_text_anchor(align)
        family = _svg_font_family(shape.font_family)
        if align == 'center':
            tx = shape.x + shape.width / 2.0
        elif align == 'right':
            tx = shape.x + shape.width
        else:
            tx = shape.x
        line_h = shape.font_size * (96.0 / 72.0) * 1.25
        tspans = []
        for idx, line in enumerate(lines):
            dy = '0' if idx == 0 else f'{line_h:.2f}'
            tspans.append(f'<tspan x="{tx:.2f}" dy="{dy}">{escape(line)}</tspan>')
        baseline_y = shape.y + shape.font_size * (96.0 / 72.0)
        return (
            f'  <text x="{tx:.2f}" y="{baseline_y:.2f}" text-anchor="{anchor}"'
            f' fill={quoteattr(stroke)} font-family={quoteattr(family)}'
            f' font-size="{shape.font_size:.2f}pt"{op_attr}{tf_attr}>'
            + ''.join(tspans)
            + '</text>'
        )

    x1, y1, x2, y2 = shape.normalized_bounds()
    w = x2 - x1
    h = y2 - y1
    common = (
        f' fill={quoteattr(fill)} stroke={quoteattr(stroke)}'
        f' stroke-width="{sw:.2f}" stroke-linejoin="round"'
        f'{dash_attr}{op_attr}{tf_attr}'
    )

    if shape.type == ShapeType.IMAGE:
        raw = assets.get(shape.asset_id) if (assets and shape.asset_id) else None
        if raw:
            b64 = base64.b64encode(raw).decode('ascii')
            return (
                f'  <image x="{x1:.2f}" y="{y1:.2f}" width="{w:.2f}" height="{h:.2f}"'
                f' href="data:image/png;base64,{b64}"{op_attr}{tf_attr} />'
            )
        return (
            f'  <rect x="{x1:.2f}" y="{y1:.2f}" width="{w:.2f}" height="{h:.2f}"'
            f' fill="#88888822" stroke="#888888" stroke-width="1.5"{op_attr}{tf_attr} />'
        )

    if shape.type == ShapeType.FRAME:
        title = escape(shape.text or 'Frame')
        frame_r = min(corner_radius * 1.25, w * 0.2, h * 0.2)
        frame_fill = 'rgba(255,255,255,0.03)' if dark else 'rgba(0,0,0,0.03)'
        frame_stroke = 'rgba(255,255,255,0.28)' if dark else 'rgba(0,0,0,0.28)'
        frame_label_fill = '#d9d9e0' if dark else '#444444'
        return (
            f'  <rect x="{x1:.2f}" y="{y1:.2f}" width="{w:.2f}" height="{h:.2f}"'
            f' rx="{frame_r:.2f}" ry="{frame_r:.2f}"'
            f' fill="{frame_fill}" stroke="{frame_stroke}" stroke-width="1.5"{op_attr} />\n'
            f'  <text x="{x1:.2f}" y="{y1 - 10.0:.2f}" font-family="sans-serif"'
            f' font-weight="bold" font-size="11pt" fill="{frame_label_fill}"{op_attr}>{title}</text>'
        )

    if shape.type == ShapeType.NOTE:
        note_fill = fill if fill != 'none' else DEFAULT_NOTE_FILL_HEX
        note_r = min(corner_radius * 0.75, w * 0.15, h * 0.15)
        body = (
            f'  <rect x="{x1:.2f}" y="{y1:.2f}" width="{w:.2f}" height="{h:.2f}"'
            f' rx="{note_r:.2f}" ry="{note_r:.2f}"'
            f' fill={quoteattr(note_fill)} stroke="rgba(0,0,0,0.15)" stroke-width="1.0"{op_attr}{tf_attr} />'
        )
        if shape.text:
            body += _svg_box_text(shape, x1, y1, w, h, DEFAULT_NOTE_TEXT_HEX, op_attr, tf_attr)
        return body

    if shape.type == ShapeType.TABLE:
        rad = min(corner_radius, w * 0.12, h * 0.12)
        header_h = min(TABLE_HEADER_H, h)
        base_bg = '#252629' if dark else '#ffffff'
        text_primary = '#f0f0f2' if dark else '#1e1e22'
        text_muted = '#adb1b8' if dark else '#61656e'
        header_tint = fill if fill != 'none' else stroke
        header_op = 0.28 if fill != 'none' else 0.14
        title = escape(shape.table_title or shape.text or TABLE_DEFAULT_TITLE)
        family = _svg_font_family(shape.font_family)
        clip_id = f'tbl-clip-{escape(shape.id)}'
        badge_hex = {'PK': '#e5a50a', 'FK': '#3584e4', 'UQ': '#2ec27e'}
        parts = [
            f'  <defs><clipPath id="{clip_id}"><rect x="{x1:.2f}" y="{y1:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{rad:.2f}" ry="{rad:.2f}" /></clipPath></defs>',
            f'  <g{op_attr}{tf_attr}>',
            f'    <rect x="{x1:.2f}" y="{y1:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{rad:.2f}" ry="{rad:.2f}" fill="{base_bg}" />',
            f'    <g clip-path="url(#{clip_id})">',
            f'      <rect x="{x1:.2f}" y="{y1:.2f}" width="{w:.2f}" height="{header_h:.2f}" fill={quoteattr(header_tint)} fill-opacity="{header_op:.2f}" />',
            f'      <line x1="{x1:.2f}" y1="{y1 + header_h:.2f}" x2="{x1 + w:.2f}" y2="{y1 + header_h:.2f}" stroke={quoteattr(stroke)} stroke-opacity="0.55" stroke-width="{max(1.0, sw * 0.65):.2f}" />',
            f'      <text x="{x1 + 12.0:.2f}" y="{y1 + header_h * 0.64:.2f}" font-family={quoteattr(family)} font-weight="bold" font-size="13pt" fill="{text_primary}">{title}</text>',
        ]
        for idx, col in enumerate(shape.table_columns):
            ry = y1 + header_h + idx * TABLE_ROW_H
            if ry + 8.0 > y2:
                break
            if idx > 0:
                parts.append(
                    f'      <line x1="{x1 + 8.0:.2f}" y1="{ry:.2f}" x2="{x2 - 8.0:.2f}" y2="{ry:.2f}" stroke={quoteattr(stroke)} stroke-opacity="0.22" stroke-width="1" />'
                )
            key = str(col.get('key', '')).strip().upper()
            cname = escape(str(col.get('name', '')))
            ctype = escape(str(col.get('type', '')))
            cx = x1 + 12.0
            if key:
                bcol = badge_hex.get(key, '#8c8c99')
                bw = max(24.0, len(key) * 7.2 + 8.0)
                bh = 16.0
                by = ry + (TABLE_ROW_H - bh) / 2.0
                parts.append(
                    f'      <rect x="{cx:.2f}" y="{by:.2f}" width="{bw:.2f}" height="{bh:.2f}" rx="4" ry="4" fill={quoteattr(bcol)} fill-opacity="0.22" stroke={quoteattr(bcol)} stroke-width="0.8" />'
                )
                parts.append(
                    f'      <text x="{cx + bw / 2.0:.2f}" y="{by + bh * 0.72:.2f}" text-anchor="middle" font-family="monospace" font-weight="bold" font-size="8pt" fill={quoteattr(bcol)}>{escape(key)}</text>'
                )
                cx += bw + 7.0
            if cname:
                parts.append(
                    f'      <text x="{cx:.2f}" y="{ry + TABLE_ROW_H * 0.65:.2f}" font-family={quoteattr(family)} font-size="10.5pt" fill="{text_primary}">{cname}</text>'
                )
            if ctype:
                parts.append(
                    f'      <text x="{x2 - 12.0:.2f}" y="{ry + TABLE_ROW_H * 0.65:.2f}" text-anchor="end" font-family="monospace" font-size="9.5pt" fill="{text_muted}">{ctype}</text>'
                )
        parts.append('    </g>')
        parts.append(
            f'    <rect x="{x1:.2f}" y="{y1:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{rad:.2f}" ry="{rad:.2f}" fill="none" stroke={quoteattr(stroke)} stroke-width="{sw:.2f}"{dash_attr} />'
        )
        parts.append('  </g>')
        return '\n'.join(parts)

    if shape.type == ShapeType.RECTANGLE:
        rect_r = min(corner_radius, w * 0.2, h * 0.2)
        body = (
            f'  <rect x="{x1:.2f}" y="{y1:.2f}" width="{w:.2f}" height="{h:.2f}"'
            f' rx="{rect_r:.2f}" ry="{rect_r:.2f}"{common} />'
        )
    elif shape.type == ShapeType.ELLIPSE:
        cx = x1 + w / 2.0
        cy = y1 + h / 2.0
        body = (
            f'  <ellipse cx="{cx:.2f}" cy="{cy:.2f}"'
            f' rx="{w / 2.0:.2f}" ry="{h / 2.0:.2f}"{common} />'
        )
    elif shape.type == ShapeType.DIAMOND:
        mx = x1 + w / 2.0
        my = y1 + h / 2.0
        pts = [(mx, y1), (x2, my), (mx, y2), (x1, my)]
        diam_r = min(corner_radius * 1.25, w * 0.12, h * 0.12)
        segs = []
        for i in range(4):
            prev_pt = pts[(i - 1) % 4]
            cur_pt = pts[i]
            next_pt = pts[(i + 1) % 4]
            v1x, v1y = prev_pt[0] - cur_pt[0], prev_pt[1] - cur_pt[1]
            v2x, v2y = next_pt[0] - cur_pt[0], next_pt[1] - cur_pt[1]
            len1 = math.hypot(v1x, v1y)
            len2 = math.hypot(v2x, v2y)
            r = min(diam_r, len1 * 0.25, len2 * 0.25) if len1 > 1e-6 and len2 > 1e-6 else 0.0
            p_in = (cur_pt[0] + v1x / len1 * r, cur_pt[1] + v1y / len1 * r) if r > 0 else cur_pt
            p_out = (cur_pt[0] + v2x / len2 * r, cur_pt[1] + v2y / len2 * r) if r > 0 else cur_pt
            segs.append(f'{"M" if i == 0 else "L"} {p_in[0]:.2f} {p_in[1]:.2f}')
            if r > 0:
                segs.append(f'Q {cur_pt[0]:.2f} {cur_pt[1]:.2f} {p_out[0]:.2f} {p_out[1]:.2f}')
        body = f'  <path d="{" ".join(segs)} Z"{common} />'
    elif shape.type == ShapeType.CYLINDER:
        rx = w / 2.0
        cap_ry = max(2.0, min(h * 0.18, w * 0.16))
        top_y = y1 + cap_ry
        bot_y = y2 - cap_ry
        cyl_d = (
            f'M {x1:.2f} {top_y:.2f}'
            f' A {rx:.2f} {cap_ry:.2f} 0 0 1 {x2:.2f} {top_y:.2f}'
            f' L {x2:.2f} {bot_y:.2f}'
            f' A {rx:.2f} {cap_ry:.2f} 0 0 1 {x1:.2f} {bot_y:.2f}'
            f' Z'
        )
        cap_d = f'M {x1:.2f} {top_y:.2f} A {rx:.2f} {cap_ry:.2f} 0 0 0 {x2:.2f} {top_y:.2f}'
        body = (
            f'  <path d="{cyl_d}"{common} />\n'
            f'  <path d="{cap_d}" fill="none" stroke={quoteattr(stroke)}'
            f' stroke-width="{sw:.2f}"{dash_attr}{op_attr}{tf_attr} />'
        )
        if shape.text:
            top_extra = min(h * 0.36, cap_ry * 1.8)
            return body + _svg_box_text(shape, x1, y1 + top_extra, w, max(12.0, h - top_extra), stroke, op_attr, tf_attr)
        return body
    else:
        return ''

    if shape.text:
        return body + _svg_box_text(shape, x1, y1, w, h, stroke, op_attr, tf_attr)
    return body


def export_svg_string(
    document: Document,
    *,
    transparent: bool = False,
    dark: bool = False,
    padding: float = DEFAULT_EXPORT_PADDING,
    assets: dict[str, bytes] | None = None,
    corner_radius: float = 8.0,
) -> str:
    """Render ``document`` as a standalone SVG XML string."""
    min_x, min_y, max_x, max_y = compute_export_bounds(document.shapes, padding=padding)
    width = max(1.0, max_x - min_x)
    height = max(1.0, max_y - min_y)

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg"'
            f' viewBox="{min_x:.2f} {min_y:.2f} {width:.2f} {height:.2f}"'
            f' width="{width:.2f}" height="{height:.2f}">'
        ),
    ]
    if not transparent:
        bg = _DEFAULT_DARK_BG if dark else _DEFAULT_LIGHT_BG
        lines.append(
            f'  <rect x="{min_x:.2f}" y="{min_y:.2f}"'
            f' width="{width:.2f}" height="{height:.2f}" fill="{bg}" />'
        )

    for shape in document.shapes:
        svg_shape = _shape_to_svg(
            shape,
            dark=dark,
            transparent=transparent,
            assets=assets,
            corner_radius=corner_radius,
        )
        if svg_shape:
            lines.append(svg_shape)

    lines.append('</svg>')
    return '\n'.join(lines) + '\n'


def export_svg(
    path: str | Path,
    document: Document,
    *,
    transparent: bool = False,
    dark: bool = False,
    padding: float = DEFAULT_EXPORT_PADDING,
    assets: dict[str, bytes] | None = None,
    corner_radius: float = 8.0,
) -> None:
    """Write ``document`` to ``path`` as an SVG file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    svg = export_svg_string(
        document,
        transparent=transparent,
        dark=dark,
        padding=padding,
        assets=assets,
        corner_radius=corner_radius,
    )
    atomic_write_bytes(target, svg.encode('utf-8'), prefix='.export-')
