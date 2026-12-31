# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent ZIP container format (``.chalk``) with content-addressed assets."""

import hashlib
import logging
import os
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from ..core.camera import Camera
from ..core.document import Document
from ..platform import user_data_dir
from .json import (
    DocumentError,
    dumps_document,
    fsync_directory,
    load_document,
    loads_document,
)

_log = logging.getLogger(__name__)
CHALK_EXTENSION = '.chalk'
DOCUMENT_MEMBER = 'document.json'
ASSETS_DIR = 'assets'
MAX_ASSET_BYTES = 25 * 1024 * 1024      # 25 MiB per asset
MAX_ARCHIVE_BYTES = 100 * 1024 * 1024   # 100 MiB total uncompressed


def asset_hash(data: bytes) -> str:
    """Return the SHA-256 hex digest identifying ``data``."""
    return hashlib.sha256(data).hexdigest()


def is_safe_zip_member(name: str) -> bool:
    """Return False for absolute paths, parent traversal, or backslash paths."""
    if not name or '\\' in name or name.startswith('/'):
        return False
    parts = PurePosixPath(name).parts
    if any(part in ('..', '') for part in parts):
        return False
    return True


_fsync_directory = fsync_directory


def save_chalk(
    path: str | Path,
    document: Document,
    camera: Camera | None = None,
    assets: dict[str, bytes] | None = None,
) -> None:
    """Atomically write ``document`` and referenced ``assets`` as a ``.chalk`` ZIP."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    used_asset_ids = {s.asset_id for s in document.shapes if s.asset_id}
    asset_map = assets or {}

    fd, tmp_name = tempfile.mkstemp(prefix='.chalkboard-', suffix='.tmp', dir=target.parent)
    replaced = False
    try:
        with os.fdopen(fd, 'wb') as handle:
            with zipfile.ZipFile(handle, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(DOCUMENT_MEMBER, dumps_document(document, camera) + '\n')
                for aid in sorted(used_asset_ids):
                    raw = asset_map.get(aid)
                    if raw is None:
                        continue
                    if len(raw) > MAX_ASSET_BYTES:
                        raise DocumentError(f'Asset {aid} exceeds maximum size limit.')
                    zf.writestr(f'{ASSETS_DIR}/{aid}', raw, compress_type=zipfile.ZIP_STORED)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
        replaced = True
        _fsync_directory(target.parent)
    except Exception:
        if not replaced:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise


def load_chalk(path: str | Path) -> tuple[Document, Camera, dict[str, bytes]]:
    """Read and validate a ``.chalk`` ZIP archive."""
    target = Path(path)
    try:
        with zipfile.ZipFile(target, 'r') as zf:
            infos = zf.infolist()
            total_uncompressed = 0
            for info in infos:
                if not is_safe_zip_member(info.filename):
                    raise DocumentError(f'Unsafe archive path rejected: {info.filename!r}')
                if info.file_size > MAX_ASSET_BYTES:
                    raise DocumentError(f'Archive member exceeds size limit: {info.filename!r}')
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_ARCHIVE_BYTES:
                    raise DocumentError('Archive exceeds maximum uncompressed size limit.')

            try:
                doc_bytes = zf.read(DOCUMENT_MEMBER)
            except KeyError as exc:
                raise DocumentError(f'Missing {DOCUMENT_MEMBER} in archive.') from exc

            doc, camera = loads_document(doc_bytes.decode('utf-8'))
            assets: dict[str, bytes] = {}
            prefix = f'{ASSETS_DIR}/'
            for info in infos:
                if info.filename.startswith(prefix) and not info.is_dir():
                    aid = info.filename[len(prefix):]
                    if aid and '/' not in aid:
                        assets[aid] = zf.read(info.filename)
            return doc, camera, assets
    except zipfile.BadZipFile as exc:
        raise DocumentError(f'Invalid .chalk archive: {exc}') from exc
    except OSError as exc:
        raise DocumentError(f'Could not read archive: {exc}') from exc


def load_board(path: str | Path) -> tuple[Document, Camera, dict[str, bytes]]:
    """Open either a ``.chalk`` ZIP archive or a legacy ``.json`` board file."""
    target = Path(path)
    if target.suffix.lower() == CHALK_EXTENSION or zipfile.is_zipfile(target):
        return load_chalk(target)
    doc, camera = load_document(target)
    return doc, camera, {}


def default_chalk_recovery_path() -> Path:
    """Return the per-user data path used for ``.chalk`` crash recovery with assets."""
    return user_data_dir() / f'recovery{CHALK_EXTENSION}'


def save_chalk_recovery(
    document: Document,
    camera: Camera | None = None,
    assets: dict[str, bytes] | None = None,
    path: Path | None = None,
) -> Path:
    target = path if path is not None else default_chalk_recovery_path()
    save_chalk(target, document, camera, assets)
    return target


def load_chalk_recovery(
    path: Path | None = None,
) -> tuple[Document, Camera, dict[str, bytes]] | None:
    target = path if path is not None else default_chalk_recovery_path()
    if not target.exists():
        return None
    try:
        return load_chalk(target)
    except DocumentError as exc:
        _log.warning('Ignoring invalid .chalk recovery file %s: %s', target, exc)
        return None


def clear_chalk_recovery(path: Path | None = None) -> None:
    target = path if path is not None else default_chalk_recovery_path()
    try:
        target.unlink(missing_ok=True)
    except OSError as exc:
        _log.warning('Could not remove .chalk recovery file %s: %s', target, exc)
