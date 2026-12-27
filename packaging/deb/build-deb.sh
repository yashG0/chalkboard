#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="${1:-$(python3 -c "import re, pathlib; print(re.search(r\"version\s*:\s*'([^']+)'\", pathlib.Path('$REPO_ROOT/meson.build').read_text()).group(1))")}"
if [[ ! "$VERSION" =~ ^[0-9A-Za-z._~+-]+$ ]]; then
  echo "ERROR: Invalid version '$VERSION' (expected [0-9A-Za-z._~+-]+)." >&2
  exit 1
fi
# Debian dpkg sorts '2.7.0-beta.1' > '2.7.0'; use '~' in control Version: so
# pre-releases sort before the final release while keeping the filename clean.
DEB_VERSION="$(printf '%s' "$VERSION" | sed -E 's/^([0-9]+\.[0-9]+\.[0-9]+)-(alpha|beta|rc)/\1~\2/')"
PKG_NAME="chalkboard"
BUILD_DIR="${REPO_ROOT}/.deb-build"
PKG_ROOT="${BUILD_DIR}/${PKG_NAME}_${VERSION}_all"
OUT_DIR="${REPO_ROOT}/dist"

rm -rf "$BUILD_DIR"
mkdir -p "$PKG_ROOT/DEBIAN" "$OUT_DIR"

meson setup "$BUILD_DIR/meson" "$REPO_ROOT" --prefix=/usr
meson compile -C "$BUILD_DIR/meson"
DESTDIR="$PKG_ROOT" meson install -C "$BUILD_DIR/meson"

# Remove generated caches; postinst/postrm and dpkg triggers refresh system caches
rm -f "$PKG_ROOT/usr/share/glib-2.0/schemas/gschemas.compiled"
rm -f "$PKG_ROOT/usr/share/applications/mimeinfo.cache"
rm -f "$PKG_ROOT/usr/share/icons/hicolor/icon-theme.cache"

# Docs and license
mkdir -p "$PKG_ROOT/usr/share/doc/${PKG_NAME}"
cp "$REPO_ROOT/COPYING" "$PKG_ROOT/usr/share/doc/${PKG_NAME}/copyright"
cp "$REPO_ROOT/README.md" "$REPO_ROOT/RELEASE_NOTES.md" "$PKG_ROOT/usr/share/doc/${PKG_NAME}/"

cat > "$PKG_ROOT/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${DEB_VERSION}
Section: graphics
Priority: optional
Architecture: all
Maintainer: Yash Gaurkar <https://github.com/yashG0/chalkboard>
Homepage: https://chalkboard.yashgaurkar.me/
Depends: python3 (>= 3.11), python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-4.0, gir1.2-adw-1, gir1.2-pango-1.0, hicolor-icon-theme, shared-mime-info
Description: Fast, offline-first native infinite whiteboard for Linux
 Chalkboard is a lightweight, offline-first native infinite whiteboard and
 diagramming application for Linux built with Python, GTK4, and Libadwaita.
 Zero accounts, Wayland-native, GPL-3.0-or-later.
EOF

cat > "$PKG_ROOT/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ -x /usr/bin/glib-compile-schemas ]; then
    glib-compile-schemas /usr/share/glib-2.0/schemas >/dev/null 2>&1 || true
fi
if [ -x /usr/bin/update-desktop-database ]; then
    update-desktop-database -q /usr/share/applications || true
fi
if [ -x /usr/bin/update-mime-database ]; then
    update-mime-database /usr/share/mime >/dev/null 2>&1 || true
fi
if [ -x /usr/bin/gtk-update-icon-cache ]; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
EOF

cat > "$PKG_ROOT/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ -x /usr/bin/glib-compile-schemas ]; then
    glib-compile-schemas /usr/share/glib-2.0/schemas >/dev/null 2>&1 || true
fi
if [ -x /usr/bin/update-desktop-database ]; then
    update-desktop-database -q /usr/share/applications || true
fi
if [ -x /usr/bin/update-mime-database ]; then
    update-mime-database /usr/share/mime >/dev/null 2>&1 || true
fi
if [ -x /usr/bin/gtk-update-icon-cache ]; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
EOF

chmod 755 "$PKG_ROOT/DEBIAN/postinst" "$PKG_ROOT/DEBIAN/postrm"

OUT_FILE="${OUT_DIR}/${PKG_NAME}_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group "$PKG_ROOT" "$OUT_FILE"
rm -rf "$BUILD_DIR"

echo "Built: $OUT_FILE"
sha256sum "$OUT_FILE"
