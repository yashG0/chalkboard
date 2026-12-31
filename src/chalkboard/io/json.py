# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent JSON document persistence, versioning, and recovery."""

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from ..core.camera import Camera
from ..core.document import Document
from ..core.shape import Shape, ShapeType, new_id
from ..core.style import Style

from ..core.style import DEFAULT_PAGE_PRESET, VALID_PAGE_PRESETS
from ..platform import user_config_dir, user_data_dir

_log = logging.getLogger(__name__)
SCHEMA_VERSION = 1
FILE_EXTENSION = '.chalkboard.json'


class DocumentError(Exception):
    """Raised when a document cannot be parsed or validated."""


class UnsupportedSchemaError(DocumentError):
    """Raised when a document uses a newer or unsupported schema version."""


def fsync_directory(directory: Path) -> None:
    """Fsync ``directory`` on POSIX so an ``os.replace`` rename survives power loss."""
    if os.name != 'posix':
        return
    flags = os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0)
    dir_fd = os.open(directory, flags)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def atomic_write_bytes(path: str | Path, data: bytes, *, prefix: str = '.chalkboard-') -> Path:
    """Atomically write ``data`` to ``path`` with temp-file and POSIX parent-dir fsync."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=prefix, suffix='.tmp', dir=target.parent)
    replaced = False
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
        replaced = True
        fsync_directory(target.parent)
    except Exception:
        if not replaced:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise
    return target


def _deserialize_shape(raw: Any) -> Shape:
    if not isinstance(raw, dict):
        raise DocumentError('Each shape entry must be a JSON object.')
    style_raw = raw.get('style')
    if style_raw is not None and not isinstance(style_raw, dict):
        raise DocumentError('Shape style must be a JSON object.')
    points_raw = raw.get('points', [])
    if not isinstance(points_raw, list):
        raise DocumentError('Shape points must be a list.')
    try:
        # Validate shape type and style explicitly before calling Shape.from_dict
        ShapeType(raw['type'])
        if style_raw is not None:
            Style.from_dict(style_raw)
        return Shape.from_dict(raw)
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise DocumentError(f'Invalid shape definition: {exc}') from exc


def serialize_document(
    document: Document,
    camera: Camera | None = None,
) -> dict[str, Any]:
    """Serialize shared ``Document`` data to a JSON-safe dict.

    When ``camera`` is provided, local view state is stored under the separate
    ``camera`` envelope key and never inside the document model itself.
    """
    payload: dict[str, Any] = {
        'schema_version': SCHEMA_VERSION,
        'id': document.id,
        'name': document.name,
        'shapes': [shape.to_dict() for shape in document.shapes],
    }
    if camera is not None:
        payload['camera'] = {
            'x': camera.x,
            'y': camera.y,
            'zoom': camera.zoom,
        }
    return payload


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
    doc_id = str(data['id']) if data.get('id') else new_id()
    doc = Document(
        id=doc_id,
        name=str(data.get('name', 'Untitled Board')),
        shapes=shapes,
    )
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

    atomic_write_bytes(target, (payload + '\n').encode('utf-8'), prefix='.chalkboard-')


def load_document(path: str | Path) -> tuple[Document, Camera]:
    """Read and deserialize a document from ``path``."""
    try:
        text = Path(path).read_text(encoding='utf-8')
    except OSError as exc:
        raise DocumentError(f'Could not read file: {exc}') from exc
    return loads_document(text)


def default_recovery_path() -> Path:
    """Return the per-user data path used for automatic crash recovery."""
    return user_data_dir() / f'recovery{FILE_EXTENSION}'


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
    except DocumentError as exc:
        _log.warning('Ignoring invalid recovery file %s: %s', target, exc)
        return None


def clear_recovery(path: Path | None = None) -> None:
    target = path if path is not None else default_recovery_path()
    try:
        target.unlink(missing_ok=True)
    except OSError as exc:
        _log.warning('Could not remove recovery file %s: %s', target, exc)


VALID_COLOR_SCHEMES = ('default', 'light', 'dark')
VALID_BACKGROUND_STYLES = ('grid', 'dots', 'none')
MIN_CORNER_RADIUS = 0
MAX_CORNER_RADIUS = 16
DEFAULT_CORNER_RADIUS = 8


def clamp_corner_radius(value: Any) -> int:
    try:
        parsed = int(round(float(value)))
    except (TypeError, ValueError):
        return DEFAULT_CORNER_RADIUS
    return max(MIN_CORNER_RADIUS, min(MAX_CORNER_RADIUS, parsed))


def default_preferences() -> dict[str, Any]:
    return {
        'color_scheme': 'default',
        'background_style': 'grid',
        'show_origin_axes': True,
        'corner_radius': DEFAULT_CORNER_RADIUS,
        'page_mode': False,
        'page_preset': DEFAULT_PAGE_PRESET,
    }


def default_preferences_path() -> Path:
    return user_config_dir() / 'preferences.json'


def load_preferences(path: Path | None = None) -> dict[str, Any]:
    prefs = default_preferences()
    target = path if path is not None else default_preferences_path()
    if not target.exists():
        return prefs
    try:
        raw = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return prefs
    if isinstance(raw, dict):
        scheme = raw.get('color_scheme')
        if scheme in VALID_COLOR_SCHEMES:
            prefs['color_scheme'] = scheme
        bg = raw.get('background_style')
        if bg in VALID_BACKGROUND_STYLES:
            prefs['background_style'] = bg
        axes = raw.get('show_origin_axes')
        if isinstance(axes, bool):
            prefs['show_origin_axes'] = axes
        if 'corner_radius' in raw:
            prefs['corner_radius'] = clamp_corner_radius(raw.get('corner_radius'))
        page_mode = raw.get('page_mode')
        if isinstance(page_mode, bool):
            prefs['page_mode'] = page_mode
        page_preset = raw.get('page_preset')
        if page_preset in VALID_PAGE_PRESETS:
            prefs['page_preset'] = page_preset
    return prefs


def save_preferences(prefs: dict[str, Any], path: Path | None = None) -> Path:
    target = path if path is not None else default_preferences_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    clean = default_preferences()
    if prefs.get('color_scheme') in VALID_COLOR_SCHEMES:
        clean['color_scheme'] = prefs['color_scheme']
    if prefs.get('background_style') in VALID_BACKGROUND_STYLES:
        clean['background_style'] = prefs['background_style']
    if isinstance(prefs.get('show_origin_axes'), bool):
        clean['show_origin_axes'] = prefs['show_origin_axes']
    if 'corner_radius' in prefs:
        clean['corner_radius'] = clamp_corner_radius(prefs.get('corner_radius'))
    if isinstance(prefs.get('page_mode'), bool):
        clean['page_mode'] = prefs['page_mode']
    if prefs.get('page_preset') in VALID_PAGE_PRESETS:
        clean['page_preset'] = prefs['page_preset']
    payload = json.dumps(clean, indent=2) + '\n'
    atomic_write_bytes(target, payload.encode('utf-8'), prefix='.prefs-')
    return target
