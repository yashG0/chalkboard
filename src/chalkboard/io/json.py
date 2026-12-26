# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent JSON document persistence, versioning, and recovery."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ..core.camera import Camera
from ..core.document import Document
from ..core.shape import Shape, ShapeType
from ..core.style import Style

SCHEMA_VERSION = 1
FILE_EXTENSION = '.chalkboard.json'


class DocumentError(Exception):
    """Raised when a document cannot be parsed or validated."""


class UnsupportedSchemaError(DocumentError):
    """Raised when a document uses a newer or unsupported schema version."""


def _serialize_shape(shape: Shape) -> dict[str, Any]:
    data: dict[str, Any] = {
        'id': shape.id,
        'type': shape.type.value,
        'x': shape.x,
        'y': shape.y,
        'width': shape.width,
        'height': shape.height,
        'rotation': shape.rotation,
        'style': shape.style.to_dict(),
    }
    if shape.type == ShapeType.FREEHAND or shape.points:
        data['points'] = [[px, py] for px, py in shape.points]
    if shape.type == ShapeType.TEXT or shape.text:
        data['text'] = shape.text
        data['font_size'] = shape.font_size
    if shape.start_arrow != 'none':
        data['start_arrow'] = shape.start_arrow
    if shape.end_arrow != 'none':
        data['end_arrow'] = shape.end_arrow
    if shape.start_binding is not None:
        data['start_binding'] = shape.start_binding
    if shape.end_binding is not None:
        data['end_binding'] = shape.end_binding
    return data


def _deserialize_shape(raw: Any) -> Shape:
    if not isinstance(raw, dict):
        raise DocumentError('Each shape entry must be a JSON object.')
    try:
        shape_id = str(raw['id'])
        shape_type = ShapeType(raw['type'])
        x = float(raw['x'])
        y = float(raw['y'])
    except (KeyError, ValueError, TypeError) as exc:
        raise DocumentError(f'Invalid shape definition: {exc}') from exc

    style_raw = raw.get('style')
    if style_raw is not None and not isinstance(style_raw, dict):
        raise DocumentError('Shape style must be a JSON object.')
    try:
        style = Style.from_dict(style_raw) if style_raw is not None else Style()
    except (ValueError, TypeError) as exc:
        raise DocumentError(f'Invalid shape style: {exc}') from exc

    points_raw = raw.get('points', [])
    if not isinstance(points_raw, list):
        raise DocumentError('Shape points must be a list.')
    try:
        points = [(float(p[0]), float(p[1])) for p in points_raw]
    except (IndexError, ValueError, TypeError) as exc:
        raise DocumentError(f'Invalid freehand points: {exc}') from exc

    default_end_arrow = 'arrow' if shape_type == ShapeType.ARROW else 'none'
    return Shape(
        id=shape_id,
        type=shape_type,
        x=x,
        y=y,
        width=float(raw.get('width', 0.0)),
        height=float(raw.get('height', 0.0)),
        rotation=float(raw.get('rotation', 0.0)),
        style=style,
        points=points,
        text=str(raw.get('text', '')),
        font_size=float(raw.get('font_size', 18.0)),
        start_arrow=str(raw.get('start_arrow', 'none')),
        end_arrow=str(raw.get('end_arrow', default_end_arrow)),
        start_binding=raw.get('start_binding'),
        end_binding=raw.get('end_binding'),
    )


def serialize_document(
    document: Document,
    camera: Camera | None = None,
) -> dict[str, Any]:
    """Serialize a ``Document`` and optional ``Camera`` to a JSON-safe dict."""
    cam = camera if camera is not None else Camera()
    return {
        'schema_version': SCHEMA_VERSION,
        'name': document.name,
        'camera': {
            'x': cam.x,
            'y': cam.y,
            'zoom': cam.zoom,
        },
        'shapes': [_serialize_shape(shape) for shape in document.shapes],
    }


def deserialize_document(data: Any) -> tuple[Document, Camera]:
    """Deserialize a parsed JSON object into ``(Document, Camera)``."""
    if not isinstance(data, dict):
        raise DocumentError('Document root must be a JSON object.')

    version = data.get('schema_version')
    if not isinstance(version, int) or version < 1:
        raise DocumentError('Missing or invalid schema_version.')
    if version > SCHEMA_VERSION:
        raise UnsupportedSchemaError(
            f'Unsupported schema version {version} (supported: up to {SCHEMA_VERSION}).'
        )

    cam_raw = data.get('camera', {})
    if not isinstance(cam_raw, dict):
        raise DocumentError('Camera section must be a JSON object.')
    try:
        camera = Camera(
            x=float(cam_raw.get('x', 0.0)),
            y=float(cam_raw.get('y', 0.0)),
            zoom=float(cam_raw.get('zoom', 1.0)),
        )
    except (ValueError, TypeError) as exc:
        raise DocumentError(f'Invalid camera settings: {exc}') from exc

    shapes_raw = data.get('shapes', [])
    if not isinstance(shapes_raw, list):
        raise DocumentError('Shapes section must be a list.')

    shapes = [_deserialize_shape(item) for item in shapes_raw]
    doc = Document(name=str(data.get('name', 'Untitled Board')), shapes=shapes)
    return doc, camera


def dumps_document(
    document: Document,
    camera: Camera | None = None,
    *,
    indent: int = 2,
) -> str:
    return json.dumps(serialize_document(document, camera), indent=indent)


def loads_document(text: str) -> tuple[Document, Camera]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DocumentError(f'Malformed JSON: {exc}') from exc
    return deserialize_document(data)


def save_document(
    path: str | Path,
    document: Document,
    camera: Camera | None = None,
) -> None:
    """Atomically write ``document`` to ``path`` as formatted JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = dumps_document(document, camera)

    fd, tmp_name = tempfile.mkstemp(prefix='.chalkboard-', suffix='.tmp', dir=target.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(payload)
            handle.write('\n')
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_document(path: str | Path) -> tuple[Document, Camera]:
    """Read and deserialize a document from ``path``."""
    try:
        text = Path(path).read_text(encoding='utf-8')
    except OSError as exc:
        raise DocumentError(f'Could not read file: {exc}') from exc
    return loads_document(text)


def default_recovery_path() -> Path:
    """Return the XDG data path used for automatic crash recovery."""
    xdg_data = os.environ.get('XDG_DATA_HOME')
    base = Path(xdg_data) if xdg_data else (Path.home() / '.local' / 'share')
    return base / 'chalkboard' / f'recovery{FILE_EXTENSION}'


def save_recovery(
    document: Document,
    camera: Camera | None = None,
    path: Path | None = None,
) -> Path:
    target = path if path is not None else default_recovery_path()
    save_document(target, document, camera)
    return target


def load_recovery(path: Path | None = None) -> tuple[Document, Camera] | None:
    target = path if path is not None else default_recovery_path()
    if not target.exists():
        return None
    try:
        return load_document(target)
    except DocumentError:
        return None


def clear_recovery(path: Path | None = None) -> None:
    target = path if path is not None else default_recovery_path()
    try:
        target.unlink(missing_ok=True)
    except OSError:
        pass
