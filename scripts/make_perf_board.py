#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate deterministic .chalk performance benchmark boards (1,000 and 10,000 shapes).

Usage:
    python3 scripts/make_perf_board.py [--out-dir builddir/perf-boards] [--seed 42]
"""

from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path
import random
import sys
import uuid

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC_DIR = _REPO_ROOT / 'src'
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from chalkboard.core.camera import Camera
from chalkboard.core.document import Document
from chalkboard.core.geometry import compute_connector_endpoints
from chalkboard.core.shape import Shape, ShapeType, new_shape
from chalkboard.core.style import Style
from chalkboard.io.container import load_chalk, save_chalk

_STROKES = ('#f0f0f2', '#4dabf7', '#51cf66', '#fcc419', '#ff6b6b', '#cc5de8')
_FILLS = ('none', '#a5d8ff', '#b2f2bb', '#ffec99', '#ffc9c9', '#eebefa')
_TEXT_SAMPLES = (
    'Service API',
    'Cache Layer',
    'Queue Worker',
    'Auth Gateway',
    'Replica DB',
    'Edge Proxy',
    'Metrics Sink',
    'नमस्ते नोट',
)


def _det_id(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def build_perf_document(total_shapes: int, seed: int = 42) -> tuple[Document, Camera]:
    """Build a deterministic board with boxes, arrows, text, and freehand strokes."""
    rng = random.Random(seed + total_shapes)
    doc = Document(id=_det_id(rng), name=f'Perf Board ({total_shapes:,} shapes)')

    # 40% boxes, 20% arrows, 20% text, 20% freehand (exact total = total_shapes)
    n_boxes = int(total_shapes * 0.4)
    n_arrows = int(total_shapes * 0.2)
    n_text = int(total_shapes * 0.2)
    n_freehand = total_shapes - (n_boxes + n_arrows + n_text)

    cols = max(1, math.ceil(math.sqrt(n_boxes)))
    cell_w = 240.0
    cell_h = 150.0
    boxes: list[Shape] = []

    for i in range(n_boxes):
        col = i % cols
        row = i // cols
        x = col * cell_w + rng.uniform(-12.0, 12.0)
        y = row * cell_h + rng.uniform(-10.0, 10.0)
        w = rng.uniform(110.0, 165.0)
        h = rng.uniform(55.0, 88.0)
        style = Style(
            stroke=rng.choice(_STROKES),
            fill=rng.choice(_FILLS),
            stroke_width=rng.choice((1.5, 2.0, 2.5)),
            rough=(i % 5 == 0),
        )
        box = new_shape(
            ShapeType.RECTANGLE,
            x,
            y,
            w,
            h,
            style=style,
            text=f'Node {i}',
            shape_id=_det_id(rng),
            seed=rng.randint(1, 2**31 - 1),
        )
        doc.add_shape(box)
        boxes.append(doc.get_shape(box.id))  # type: ignore[arg-type]

    for i in range(n_arrows):
        src = boxes[i % len(boxes)]
        # Connect to right neighbor when available, else next row / wrap
        dst_idx = i + 1 if (i + 1) < len(boxes) else (i + cols) % len(boxes)
        if dst_idx == (i % len(boxes)):
            dst_idx = (dst_idx + 1) % len(boxes)
        dst = boxes[dst_idx]
        (sx, sy), (ex, ey) = compute_connector_endpoints(src, dst)
        arr = new_shape(
            ShapeType.ARROW,
            sx,
            sy,
            ex - sx,
            ey - sy,
            style=Style(stroke=rng.choice(_STROKES), stroke_width=2.0),
            start_binding=src.id,
            end_binding=dst.id,
            curve_offset=rng.choice((0.0, 0.0, 18.0, -18.0)),
            shape_id=_det_id(rng),
            seed=rng.randint(1, 2**31 - 1),
        )
        doc.add_shape(arr)

    rows = max(1, math.ceil(n_boxes / cols))
    world_w = cols * cell_w
    world_h = rows * cell_h

    for i in range(n_text):
        tx = rng.uniform(0.0, max(100.0, world_w))
        ty = rng.uniform(0.0, max(100.0, world_h))
        label = new_shape(
            ShapeType.TEXT,
            tx,
            ty,
            120.0,
            30.0,
            style=Style(stroke=rng.choice(_STROKES), stroke_width=1.5),
            text=f'{rng.choice(_TEXT_SAMPLES)} #{i}',
            font_size=rng.choice((14.0, 16.0, 20.0)),
            shape_id=_det_id(rng),
            seed=rng.randint(1, 2**31 - 1),
        )
        doc.add_shape(label)

    for i in range(n_freehand):
        fx = rng.uniform(0.0, max(100.0, world_w))
        fy = rng.uniform(0.0, max(100.0, world_h))
        n_pts = rng.randint(8, 16)
        pts: list[tuple[float, float]] = [(0.0, 0.0)]
        pressures: list[float] = [0.5]
        cx, cy = 0.0, 0.0
        for _ in range(n_pts - 1):
            cx += rng.uniform(6.0, 18.0)
            cy += rng.uniform(-12.0, 12.0)
            pts.append((round(cx, 2), round(cy, 2)))
            pressures.append(round(rng.uniform(0.25, 0.95), 3))
        stroke = new_shape(
            ShapeType.FREEHAND,
            fx,
            fy,
            0.0,
            0.0,
            style=Style(stroke=rng.choice(_STROKES), stroke_width=rng.choice((2.0, 3.0))),
            points=pts,
            pressures=pressures,
            shape_id=_det_id(rng),
            seed=rng.randint(1, 2**31 - 1),
        )
        doc.add_shape(stroke)

    doc._ensure_z_indices()
    cam = Camera(x=0.0, y=0.0, zoom=1.0)
    return doc, cam


def main() -> int:
    parser = argparse.ArgumentParser(description='Generate fixed-seed .chalk perf test boards.')
    parser.add_argument(
        '--out-dir',
        type=Path,
        default=_REPO_ROOT / 'builddir' / 'perf-boards',
        help='Directory to write perf_1000.chalk and perf_10000.chalk (default: builddir/perf-boards)',
    )
    parser.add_argument('--seed', type=int, default=42, help='Fixed PRNG seed (default: 42)')
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for count in (1_000, 10_000):
        out_path = args.out_dir / f'perf_{count}.chalk'
        doc, cam = build_perf_document(count, seed=args.seed)
        save_chalk(out_path, doc, cam)
        loaded_doc, _loaded_cam, loaded_assets = load_chalk(out_path)
        assert len(loaded_doc.shapes) == count, f'Expected {count} shapes, got {len(loaded_doc.shapes)}'
        counts = Counter(s.type.value for s in loaded_doc.shapes)
        size_kb = out_path.stat().st_size / 1024.0
        print(
            f'OK {out_path} ({size_kb:.1f} KiB) — '
            f'shapes={len(loaded_doc.shapes)}, assets={len(loaded_assets)}, '
            f'breakdown={dict(sorted(counts.items()))}'
        )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
