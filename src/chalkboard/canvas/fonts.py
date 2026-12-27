# SPDX-License-Identifier: GPL-3.0-or-later
"""Runtime registration for bundled Chalkboard fonts via fontconfig."""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
from pathlib import Path

_log = logging.getLogger(__name__)
_REGISTERED_FILES: set[str] = set()
_FONTCONFIG_LIB: ctypes.CDLL | None = None
_FONTCONFIG_TRIED = False

BUNDLED_FONT_FILES: tuple[str, ...] = ('Shantell_Sans-Informal_Regular.ttf',)


def _get_fontconfig() -> ctypes.CDLL | None:
    global _FONTCONFIG_LIB, _FONTCONFIG_TRIED
    if _FONTCONFIG_TRIED:
        return _FONTCONFIG_LIB
    _FONTCONFIG_TRIED = True
    try:
        lib_name = ctypes.util.find_library('fontconfig') or 'libfontconfig.so.1'
        lib = ctypes.CDLL(lib_name)
        lib.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.FcConfigAppFontAddFile.restype = ctypes.c_int
        _FONTCONFIG_LIB = lib
    except Exception as exc:
        _log.debug('Could not load libfontconfig for bundled fonts: %s', exc)
        _FONTCONFIG_LIB = None
    return _FONTCONFIG_LIB


def _candidate_font_dirs(pkgdatadir: str | None = None) -> list[Path]:
    dirs: list[Path] = []
    if pkgdatadir:
        dirs.append(Path(pkgdatadir) / 'fonts')
    appdir = os.environ.get('CHALKBOARD_APPDIR')
    if appdir:
        dirs.append(Path(appdir) / 'usr' / 'share' / 'chalkboard' / 'fonts')
    # Source checkout (dev / meson test)
    dirs.append(Path(__file__).resolve().parents[3] / 'data' / 'fonts')
    # Standard install locations
    dirs.extend([
        Path('/app/share/chalkboard/fonts'),
        Path('/usr/share/chalkboard/fonts'),
        Path('/usr/local/share/chalkboard/fonts'),
    ])
    return dirs


def ensure_bundled_fonts(pkgdatadir: str | None = None) -> list[str]:
    """Register bundled fonts with fontconfig once per process.

    Returns the list of font file paths registered (including previously registered ones).
    """
    lib = _get_fontconfig()
    if lib is None:
        return []
    for folder in _candidate_font_dirs(pkgdatadir):
        if not folder.is_dir():
            continue
        found_any = False
        for filename in BUNDLED_FONT_FILES:
            fpath = folder / filename
            if not fpath.is_file():
                continue
            found_any = True
            key = str(fpath.resolve())
            if key in _REGISTERED_FILES:
                continue
            try:
                ok = lib.FcConfigAppFontAddFile(None, os.fsencode(key))
                if ok:
                    _REGISTERED_FILES.add(key)
                else:
                    _log.warning('FcConfigAppFontAddFile failed for %s', key)
            except Exception as exc:
                _log.warning('Failed registering font %s: %s', key, exc)
        if found_any:
            break
    return sorted(_REGISTERED_FILES)
