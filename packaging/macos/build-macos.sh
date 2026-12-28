#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Builds a self-contained Chalkboard.app and .dmg on macOS from Homebrew GTK4/Libadwaita/Python.
# Optional signing: export CODESIGN_IDENTITY="Developer ID Application: <Your Name> (<TEAMID>)"
# Usage: [VERSION_OVERRIDE=2.7.0-beta.2] bash packaging/macos/build-macos.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DEFAULT_VERSION="$(python3 -c "import sys; sys.path.insert(0, '$ROOT/src'); from chalkboard.config import APP_VERSION; print(APP_VERSION)")"
VERSION="${VERSION_OVERRIDE:-$DEFAULT_VERSION}"
if [[ ! "$VERSION" =~ ^[0-9A-Za-z._+-]+$ ]]; then
  echo "ERROR: Invalid version '$VERSION' (expected [0-9A-Za-z._+-]+)." >&2
  exit 1
fi
BUILD="$ROOT/build-mac"
APP="$ROOT/dist/Chalkboard.app"
DMG="$ROOT/dist/Chalkboard-${VERSION}-macOS.dmg"
BREW_PREFIX="$(brew --prefix)"

rm -rf "$BUILD" "$APP" "$DMG"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/share/chalkboard" \
  "$APP/Contents/Resources/share/glib-2.0/schemas" \
  "$APP/Contents/Resources/lib" \
  "$APP/Contents/Resources/licenses" \
  "$APP/Contents/Frameworks"

meson setup "$BUILD" "$ROOT" --prefix="$ROOT/build-mac-stage"
meson compile -C "$BUILD"
meson install -C "$BUILD"

cp -r "$ROOT/build-mac-stage/share/chalkboard/." "$APP/Contents/Resources/share/chalkboard/"
cp -r "$ROOT/build-mac-stage/share/glib-2.0/schemas/." "$APP/Contents/Resources/share/glib-2.0/schemas/"
cp -r "$BREW_PREFIX/share/glib-2.0/schemas/." "$APP/Contents/Resources/share/glib-2.0/schemas/"
glib-compile-schemas "$APP/Contents/Resources/share/glib-2.0/schemas"
rm -rf "$ROOT/build-mac-stage"

# Copy GI typelibs and Python packages (PyGObject + pycairo)
cp -r "$BREW_PREFIX/lib/girepository-1.0" "$APP/Contents/Resources/lib/"
cp -r "$BREW_PREFIX/lib/python"3.* "$APP/Contents/Resources/lib/"

# Bundle runtime dylibs referenced by GTK4/Libadwaita/Pango/Cairo/GI
# NOTE: A production release must also run dylibbundler (or equivalent) to
# rewrite all /opt/homebrew/opt/... install names to @executable_path/../Frameworks.
if command -v dylibbundler >/dev/null 2>&1; then
  dylibbundler -od -b -d "$APP/Contents/Frameworks" -p @executable_path/../Frameworks/ \
    -x "$BREW_PREFIX/lib/libgtk-4.1.dylib" \
    -x "$BREW_PREFIX/lib/libadwaita-1.0.dylib" \
    -x "$BREW_PREFIX/lib/libpangocairo-1.0.0.dylib" \
    -x "$BREW_PREFIX/lib/libcairo.2.dylib"
else
  echo "WARNING: dylibbundler not installed; resulting .app requires Homebrew on the host." >&2
fi

# App icon & licenses
cp "$ROOT/packaging/macos/Chalkboard.icns" "$APP/Contents/Resources/Chalkboard.icns"
cp "$ROOT/COPYING" "$APP/Contents/Resources/licenses/CHALKBOARD-GPL-3.0.txt"
cp "$ROOT/data/fonts/OFL.txt" "$APP/Contents/Resources/licenses/SHANTELL-SANS-OFL.txt"
cp "$ROOT/packaging/THIRD_PARTY_LICENSES.md" "$APP/Contents/Resources/licenses/"

# Info.plist
sed "s/@VERSION@/${VERSION}/g" "$ROOT/packaging/macos/Info.plist.in" > "$APP/Contents/Info.plist"

# App launcher (uses bundled Python/GI paths)
cat > "$APP/Contents/MacOS/Chalkboard" <<'EOF'
#!/bin/sh
set -e
CONTENTS="$(cd "$(dirname "$0")/.." && pwd)"
export GI_TYPELIB_PATH="$CONTENTS/Resources/lib/girepository-1.0"
export GSETTINGS_SCHEMA_DIR="$CONTENTS/Resources/share/glib-2.0/schemas"
export XDG_DATA_DIRS="$CONTENTS/Resources/share"
export DYLD_LIBRARY_PATH="$CONTENTS/Frameworks:${DYLD_LIBRARY_PATH:-}"
export PYTHONPATH="$CONTENTS/Resources/share/chalkboard$(for d in "$CONTENTS"/Resources/lib/python3.*/site-packages; do [ -d "$d" ] && printf ':%s' "$d"; done)"
exec python3 - <<'PYEOF' "$@"
import os, sys
from pathlib import Path
import gi
from gi.repository import Gio
pkgdatadir = Path(os.environ['XDG_DATA_DIRS']) / 'chalkboard'
res = Gio.Resource.load(str(pkgdatadir / 'chalkboard.gresource'))
res._register()
from chalkboard import main
from chalkboard.config import APP_VERSION
sys.exit(main.main(APP_VERSION, str(pkgdatadir)))
PYEOF
EOF
chmod +x "$APP/Contents/MacOS/Chalkboard"

# Optional code signing (only when a real Developer ID identity is provided)
if [[ -n "${CODESIGN_IDENTITY:-}" ]]; then
  codesign --force --deep --options runtime --sign "$CODESIGN_IDENTITY" "$APP"
else
  echo "NOTE: CODESIGN_IDENTITY not set; .app is unsigned (Gatekeeper will warn on clean Macs)." >&2
fi

hdiutil create -volname "Chalkboard ${VERSION}" -srcfolder "$APP" -ov -format UDZO "$DMG"
echo "Created: $DMG"
