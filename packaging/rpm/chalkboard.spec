Name:           chalkboard
Version:        2.6.7
Release:        1%{?dist}
Summary:        Fast, offline-first native infinite whiteboard for Linux

License:        GPL-3.0-or-later
URL:            https://chalkboard.yashgaurkar.me/
Source0:        https://github.com/yashG0/chalkboard/archive/refs/tags/v%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  meson >= 1.0.0
BuildRequires:  ninja-build
BuildRequires:  gettext
BuildRequires:  glib2-devel
BuildRequires:  python3-devel
BuildRequires:  python3-gobject
BuildRequires:  python3-cairo
BuildRequires:  gtk4
BuildRequires:  libadwaita
BuildRequires:  pango
BuildRequires:  desktop-file-utils
BuildRequires:  appstream

Requires:       python3
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gtk4
Requires:       libadwaita
Requires:       pango
Requires:       hicolor-icon-theme
Requires:       shared-mime-info

%description
Chalkboard is a lightweight, offline-first native infinite whiteboard and
diagramming application for Linux, built with Python, GTK4, and Libadwaita.
Draw rounded shapes, curved arrows with border anchoring and transparent-cutout
labels, inline multi-line Pango-measured text, pressure-sensitive freehand
strokes, frames, sticky notes, and organic sketchy diagrams with zero accounts
or cloud dependencies.

%prep
%autosetup -n %{name}-%{version}

%build
%meson
%meson_build

%install
%meson_install

%check
%meson_test

%files
%license COPYING
%doc README.md RELEASE_NOTES.md
%{_bindir}/chalkboard
%{_datadir}/chalkboard/
%{_datadir}/applications/me.yashgaurkar.Chalkboard.desktop
%{_datadir}/metainfo/me.yashgaurkar.Chalkboard.metainfo.xml
%{_datadir}/glib-2.0/schemas/me.yashgaurkar.Chalkboard.gschema.xml
%{_datadir}/mime/packages/me.yashgaurkar.Chalkboard.xml
%{_datadir}/dbus-1/services/me.yashgaurkar.Chalkboard.service
%{_datadir}/icons/hicolor/scalable/apps/me.yashgaurkar.Chalkboard.svg
%{_datadir}/icons/hicolor/symbolic/apps/me.yashgaurkar.Chalkboard-symbolic.svg

%changelog
* Thu Dec 31 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.6.7-1
- Make .chalk, JSON, preferences, SVG, and PNG writes crash-safe with temp-file and POSIX parent-dir fsync

* Thu Dec 31 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.6.6-1
- Fix tldraw-style inline text editing/auto-sizing and add native Database Table shape (G)

* Mon Dec 28 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.6.5-1
- Replace colour and symbolic app icons with the new three-chalk emblem
- Add generated Windows .ico and macOS .icns icons to packaging scripts

* Mon Dec 28 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.6.4-1
- Replace Focus Mode top text pill with subtle edge-reveal circular icon button
- Add 2s minimum hold on enter/edge touch and restrict trigger to top edge

* Mon Dec 28 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.6.3-1
- Add native GTK4 Focus Mode (Ctrl+Shift+F) with top-edge hover exit pill and F11 fullscreen
- Lift toast notifications above bottom floating toolbar in normal mode
- Fix inspector button default state, Focus Mode compact leak, stale autosave retry timer, and tooltips

* Mon Dec 28 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.6.2-1
- Explicit Document.clone() autosave snapshots & gesture/edit deferral
- Revision-keyed SpatialGrid culling (~7x lower 10k-shape CPU frame time)
- Documentation, screenshot refresh, and CI job cleanup

* Sun Dec 27 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.6.1-1
- Hotfix: restore autosave snapshot (copy.deepcopy) and fix SpatialGrid signature

* Sun Dec 27 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.6.0-1
- Update to Chalkboard 2.6.0 (64 MB LRU, zero-dup GPU cache, async autosave, SpatialGrid, bug fixes)

* Sun Dec 27 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.5.0-1
- Update to Chalkboard 2.5.0 (GPU texture cache, Draw font, cylinder shape, tldraw arrows, What's New)

* Sun Dec 27 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.4.0-1
- Update to Chalkboard 2.4.0 (click stability & self-snap fixes)

* Sat Dec 26 2026 Yash Gaurkar <yashg0@users.noreply.github.com> - 2.3.0-1
- Initial Fedora Copr package for Chalkboard 2.3.0
