#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Stages a self-contained Windows bundle (Python + GTK4 + Libadwaita + Pango + fonts)
# under dist-win/Chalkboard/ from an MSYS2 UCRT64 shell.
# Usage: bash packaging/windows/build-windows.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/dist-win/Chalkboard"
BUILD="$ROOT/build-win"
PREFIX="/ucrt64"

if [[ "${MSYSTEM:-}" != "UCRT64" ]]; then
  echo "ERROR: Run this script inside an MSYS2 UCRT64 shell (MSYSTEM=UCRT64)." >&2
  exit 1
fi

rm -rf "$OUT" "$BUILD"
mkdir -p "$OUT/bin" "$OUT/lib" "$OUT/share/chalkboard" "$OUT/share/glib-2.0/schemas" "$OUT/licenses"

meson setup "$BUILD" "$ROOT" --prefix="$OUT/staging"
meson compile -C "$BUILD"
meson install -C "$BUILD"

cp -r "$OUT/staging/share/chalkboard/." "$OUT/share/chalkboard/"
cp -r "$OUT/staging/share/glib-2.0/schemas/." "$OUT/share/glib-2.0/schemas/"
if [[ -d "$OUT/staging/share/icons" ]]; then
  mkdir -p "$OUT/share/icons"
  cp -r "$OUT/staging/share/icons/." "$OUT/share/icons/"
fi
rm -rf "$OUT/staging"

# Bundle Python runtime, PyGObject, cairo, and GI typelibs
cp "$PREFIX/bin/python.exe" "$PREFIX/bin/pythonw.exe" "$OUT/bin/"
cp -r "$PREFIX/lib/python"3.* "$OUT/lib/"
cp -r "$PREFIX/lib/girepository-1.0" "$OUT/lib/"
cp -r "$PREFIX/share/glib-2.0/schemas/." "$OUT/share/glib-2.0/schemas/"
glib-compile-schemas "$OUT/share/glib-2.0/schemas"

# Collect gdk-pixbuf loaders and Adwaita icons so UI icons work on a clean Windows PC
if [[ -d "$PREFIX/lib/gdk-pixbuf-2.0" ]]; then
  cp -r "$PREFIX/lib/gdk-pixbuf-2.0" "$OUT/lib/"
fi
if [[ -d "$PREFIX/share/icons/Adwaita" ]]; then
  mkdir -p "$OUT/share/icons"
  cp -r "$PREFIX/share/icons/Adwaita" "$OUT/share/icons/"
fi

# Collect runtime DLLs from MSYS2 UCRT64
cp "$PREFIX/bin/"*.dll "$OUT/bin/"

# Bundle icons and licenses required for redistribution
cp "$ROOT/packaging/windows/chalkboard.ico" "$OUT/chalkboard.ico"
cp "$ROOT/COPYING" "$OUT/licenses/CHALKBOARD-GPL-3.0.txt"
cp "$ROOT/data/fonts/OFL.txt" "$OUT/licenses/SHANTELL-SANS-OFL.txt"
cp "$ROOT/packaging/THIRD_PARTY_LICENSES.md" "$OUT/licenses/"

cat > "$OUT/chalkboard-launcher.py" <<'EOF'
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
bin_dir = root / 'bin'
if hasattr(os, 'add_dll_directory'):
    os.add_dll_directory(str(bin_dir))
os.environ['PATH'] = str(bin_dir) + os.pathsep + os.environ.get('PATH', '')
os.environ['GI_TYPELIB_PATH'] = str(root / 'lib' / 'girepository-1.0')
os.environ['GSETTINGS_SCHEMA_DIR'] = str(root / 'share' / 'glib-2.0' / 'schemas')
os.environ['XDG_DATA_DIRS'] = str(root / 'share')

pkgdatadir = root / 'share' / 'chalkboard'
sys.path.insert(0, str(pkgdatadir))

import gi
from gi.repository import Gio
res = Gio.Resource.load(str(pkgdatadir / 'chalkboard.gresource'))
res._register()

from chalkboard import main
from chalkboard.config import APP_VERSION
sys.exit(main.main(APP_VERSION, str(pkgdatadir)))
EOF

echo "Staged Windows bundle at: $OUT"
echo "Next step (requires Inno Setup 6): iscc /DAppVersion=<ver> packaging/windows/chalkboard.iss"
