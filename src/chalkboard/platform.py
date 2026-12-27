# SPDX-License-Identifier: GPL-3.0-or-later
"""Single source of truth for OS differences across Linux, Windows, and macOS.

Pure Python stdlib only (no GTK, Gdk, Cairo, or Pango imports).
"""

from __future__ import annotations

import os
from pathlib import Path
import sys

APP_DIR_LINUX = 'chalkboard'
APP_DIR_NATIVE = 'Chalkboard'


def platform_name(sys_platform: str | None = None) -> str:
    """Return canonical platform name: ``'linux'``, ``'windows'``, or ``'macos'``."""
    plat = sys.platform if sys_platform is None else sys_platform
    if plat == 'darwin':
        return 'macos'
    if plat.startswith('win') or plat in ('cygwin', 'msys'):
        return 'windows'
    return 'linux'


def is_macos(sys_platform: str | None = None) -> bool:
    return platform_name(sys_platform) == 'macos'


def is_windows(sys_platform: str | None = None) -> bool:
    return platform_name(sys_platform) == 'windows'


def is_linux(sys_platform: str | None = None) -> bool:
    return platform_name(sys_platform) == 'linux'


def user_data_dir(
    *,
    sys_platform: str | None = None,
    env: dict[str, str] | None = None,
    home: Path | None = None,
) -> Path:
    """Return the per-user application data directory for recovery files.

    - Linux: ``$XDG_DATA_HOME/chalkboard`` or ``~/.local/share/chalkboard``
    - Windows: ``%APPDATA%/Chalkboard`` or ``~/AppData/Roaming/Chalkboard``
    - macOS: ``~/Library/Application Support/Chalkboard``
    """
    environ = os.environ if env is None else env
    home_dir = Path.home() if home is None else home
    plat = platform_name(sys_platform)
    if plat == 'windows':
        appdata = environ.get('APPDATA')
        base = Path(appdata) if appdata else (home_dir / 'AppData' / 'Roaming')
        return base / APP_DIR_NATIVE
    if plat == 'macos':
        return home_dir / 'Library' / 'Application Support' / APP_DIR_NATIVE
    xdg_data = environ.get('XDG_DATA_HOME')
    base = Path(xdg_data) if xdg_data else (home_dir / '.local' / 'share')
    return base / APP_DIR_LINUX


def user_config_dir(
    *,
    sys_platform: str | None = None,
    env: dict[str, str] | None = None,
    home: Path | None = None,
) -> Path:
    """Return the per-user configuration directory for ``preferences.json``.

    - Linux: ``$XDG_CONFIG_HOME/chalkboard`` or ``~/.config/chalkboard``
    - Windows: ``%APPDATA%/Chalkboard`` or ``~/AppData/Roaming/Chalkboard``
    - macOS: ``~/Library/Application Support/Chalkboard``
    """
    environ = os.environ if env is None else env
    home_dir = Path.home() if home is None else home
    plat = platform_name(sys_platform)
    if plat == 'windows':
        appdata = environ.get('APPDATA')
        base = Path(appdata) if appdata else (home_dir / 'AppData' / 'Roaming')
        return base / APP_DIR_NATIVE
    if plat == 'macos':
        return home_dir / 'Library' / 'Application Support' / APP_DIR_NATIVE
    xdg_config = environ.get('XDG_CONFIG_HOME')
    base = Path(xdg_config) if xdg_config else (home_dir / '.config')
    return base / APP_DIR_LINUX


def primary_accel(key: str, *, shift: bool = False) -> str:
    """Return a GTK4 accelerator using ``<Primary>`` (Command on macOS, Ctrl elsewhere)."""
    return f'<Primary><Shift>{key}' if shift else f'<Primary>{key}'


def format_shortcut(
    key: str,
    *,
    shift: bool = False,
    sys_platform: str | None = None,
) -> str:
    """Format a user-facing shortcut string (e.g. ``⌘Z`` on macOS, ``Ctrl+Z`` elsewhere)."""
    if is_macos(sys_platform):
        return f'⇧⌘{key}' if shift else f'⌘{key}'
    return f'Ctrl+Shift+{key}' if shift else f'Ctrl+{key}'


def candidate_font_dirs(
    pkgdatadir: str | None = None,
    *,
    sys_platform: str | None = None,
    env: dict[str, str] | None = None,
) -> list[Path]:
    """Return ordered candidate directories that may contain bundled fonts."""
    environ = os.environ if env is None else env
    plat = platform_name(sys_platform)
    dirs: list[Path] = []
    if pkgdatadir:
        dirs.append(Path(pkgdatadir) / 'fonts')
    appdir = environ.get('CHALKBOARD_APPDIR')
    if appdir:
        dirs.append(Path(appdir) / 'usr' / 'share' / 'chalkboard' / 'fonts')
    # Source checkout (dev / meson test)
    dirs.append(Path(__file__).resolve().parents[2] / 'data' / 'fonts')
    if plat == 'macos':
        exe_dir = Path(sys.executable).resolve().parent
        dirs.extend([
            exe_dir.parent / 'Resources' / 'share' / 'chalkboard' / 'fonts',
            Path('/opt/homebrew/share/chalkboard/fonts'),
            Path('/usr/local/share/chalkboard/fonts'),
        ])
    elif plat == 'windows':
        dirs.extend([
            Path(sys.prefix) / 'share' / 'chalkboard' / 'fonts',
        ])
    else:
        dirs.extend([
            Path('/app/share/chalkboard/fonts'),
            Path('/usr/share/chalkboard/fonts'),
            Path('/usr/local/share/chalkboard/fonts'),
        ])
    return dirs
