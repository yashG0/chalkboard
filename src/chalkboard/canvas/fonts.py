# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-platform runtime registration for bundled Chalkboard fonts.

- Linux: fontconfig (``libfontconfig.so.1``)
- Windows: ``Pango.FontMap.add_font_file`` (Pango >= 1.56, DirectWrite-safe),
  plus Win32 ``gdi32.AddFontResourceExW(..., FR_PRIVATE, 0)`` and
  ``libfontconfig-1.dll`` if bundled (older Pango / GDI fallback)
- macOS: CoreText ``CTFontManagerRegisterFontsForURL`` (process scope) and
  ``libfontconfig.1.dylib`` if available
"""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
from pathlib import Path

from ..platform import candidate_font_dirs, is_macos, is_windows

_log = logging.getLogger(__name__)
_REGISTERED_FILES: set[str] = set()
_FONTCONFIG_LIB: ctypes.CDLL | None = None
_FONTCONFIG_TRIED = False

BUNDLED_FONT_FILES: tuple[str, ...] = ('Shantell_Sans-Informal_Regular.ttf',)
_FR_PRIVATE = 0x10
_K_CT_FONT_MANAGER_SCOPE_PROCESS = 1


def _get_fontconfig() -> ctypes.CDLL | None:
    global _FONTCONFIG_LIB, _FONTCONFIG_TRIED
    if _FONTCONFIG_TRIED:
        return _FONTCONFIG_LIB
    _FONTCONFIG_TRIED = True
    fallbacks = (
        ('libfontconfig-1.dll',)
        if is_windows()
        else (('libfontconfig.1.dylib', 'libfontconfig.dylib') if is_macos() else ('libfontconfig.so.1',))
    )
    names = []
    found = ctypes.util.find_library('fontconfig')
    if found:
        names.append(found)
    names.extend(fallbacks)
    for name in names:
        try:
            lib = ctypes.CDLL(name)
            lib.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            lib.FcConfigAppFontAddFile.restype = ctypes.c_int
            _FONTCONFIG_LIB = lib
            return _FONTCONFIG_LIB
        except Exception as exc:
            _log.debug('Could not load %s for bundled fonts: %s', name, exc)
    _FONTCONFIG_LIB = None
    return None


def _register_fontconfig(path: str) -> bool:
    lib = _get_fontconfig()
    if lib is None:
        return False
    try:
        return bool(lib.FcConfigAppFontAddFile(None, os.fsencode(path)))
    except Exception as exc:
        _log.warning('FcConfigAppFontAddFile failed for %s: %s', path, exc)
        return False


def _register_windows(path: str) -> bool:
    try:
        gdi32 = ctypes.windll.gdi32  # type: ignore[attr-defined]
        gdi32.AddFontResourceExW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
        gdi32.AddFontResourceExW.restype = ctypes.c_int
        return gdi32.AddFontResourceExW(path, _FR_PRIVATE, None) > 0
    except Exception as exc:
        _log.warning('AddFontResourceExW failed for %s: %s', path, exc)
        return False


def _register_macos(path: str) -> bool:
    try:
        cf = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        ct = ctypes.CDLL('/System/Library/Frameworks/CoreText.framework/CoreText')
        cf.CFURLCreateFromFileSystemRepresentation.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_long,
            ctypes.c_bool,
        ]
        cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        ct.CTFontManagerRegisterFontsForURL.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        ct.CTFontManagerRegisterFontsForURL.restype = ctypes.c_bool

        raw = os.fsencode(path)
        url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), False)
        if not url:
            return False
        try:
            err = ctypes.c_void_p(None)
            ok = bool(ct.CTFontManagerRegisterFontsForURL(url, _K_CT_FONT_MANAGER_SCOPE_PROCESS, ctypes.byref(err)))
            if err.value:
                cf.CFRelease(err)
            return ok
        finally:
            cf.CFRelease(url)
    except Exception as exc:
        _log.warning('CTFontManagerRegisterFontsForURL failed for %s: %s', path, exc)
        return False


def _register_pango(path: str) -> bool:
    """Register a font file directly on Pango's active FontMap (Pango >= 1.56).

    DirectWrite on Windows ignores GDI ``AddFontResourceExW(..., FR_PRIVATE)``,
    so ``add_font_file`` is required for MSYS2 / DirectWrite Pango builds.
    """
    try:
        import gi

        gi.require_version('Pango', '1.0')
        gi.require_version('PangoCairo', '1.0')
        from gi.repository import PangoCairo

        font_map = PangoCairo.font_map_get_default()
        if not hasattr(font_map, 'add_font_file'):
            _log.debug('Pango FontMap %s does not support add_font_file', type(font_map).__name__)
            return False
        return bool(font_map.add_font_file(path))
    except Exception as exc:
        _log.warning('Pango FontMap.add_font_file failed for %s: %s', path, exc)
        return False


def ensure_bundled_fonts(pkgdatadir: str | None = None) -> list[str]:
    """Register bundled fonts for the current process across Linux, Windows, and macOS.

    Returns the sorted list of registered font file paths.
    """
    for folder in candidate_font_dirs(pkgdatadir):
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
            ok = _register_fontconfig(key)
            if is_windows():
                ok = _register_pango(key) or ok
                ok = _register_windows(key) or ok
            elif is_macos():
                ok = _register_macos(key) or ok
            if not ok:
                ok = _register_pango(key)
            if ok:
                _REGISTERED_FILES.add(key)
            else:
                _log.warning('Could not register bundled font %s', key)
        if found_any:
            break
    return sorted(_REGISTERED_FILES)


def describe_pango_font_env() -> str:
    """Return Pango version and FontMap type for diagnostic test messages."""
    try:
        import gi

        gi.require_version('Pango', '1.0')
        gi.require_version('PangoCairo', '1.0')
        from gi.repository import Pango, PangoCairo

        font_map = PangoCairo.font_map_get_default()
        return (
            f'pango={Pango.version_string()}, '
            f'font_map={type(font_map).__name__}, '
            f'add_font_file={hasattr(font_map, "add_font_file")}'
        )
    except Exception as exc:
        return f'pango_probe_error={exc}'


def verify_font_available(family_name: str) -> bool:
    """Return True if Pango's active font map exposes ``family_name`` (not a fallback)."""
    try:
        import gi

        gi.require_version('Pango', '1.0')
        gi.require_version('PangoCairo', '1.0')
        from gi.repository import PangoCairo

        font_map = PangoCairo.font_map_get_default()
        target = family_name.strip().lower()
        return any(fam.get_name().strip().lower() == target for fam in font_map.list_families())
    except Exception as exc:
        _log.warning('Could not verify Pango font %s: %s', family_name, exc)
        return False
