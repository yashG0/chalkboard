# Third-Party Licenses for Bundled Distributions

When redistributing Chalkboard as a standalone **Windows installer** or **macOS `.app` / `.dmg`** bundling Python, GTK4, Libadwaita, and their runtime dependencies, the corresponding copyright notices and license texts must be included inside the bundle (`licenses/` on Windows, `Contents/Resources/licenses/` on macOS).

| Component | License | Role |
|---|---|---|
| **Chalkboard** | GPL-3.0-or-later | Application source code (`COPYING`) |
| **Shantell Sans Informal** | SIL Open Font License 1.1 (`data/fonts/OFL.txt`) | Bundled `Draw` handwritten font |
| **Python (CPython)** | PSF-2.0 | Embedded interpreter |
| **GTK 4** | LGPL-2.1-or-later | UI toolkit |
| **Libadwaita** | LGPL-2.1-or-later | Adaptive UI widgets & theming |
| **GLib / GIO / GObject** | LGPL-2.1-or-later | Runtime, async I/O, GSettings, GI |
| **GObject Introspection** | LGPL-2.1-or-later (runtime) / MIT (tools) | Python-to-C bindings metadata |
| **PyGObject** | LGPL-2.1-or-later | Python GI bindings |
| **Pango / PangoCairo** | LGPL-2.1-or-later | Text layout, wrapping, Devanagari shaping |
| **HarfBuzz** | Old MIT | OpenType complex-script text shaping |
| **Cairo** | LGPL-2.1-only OR MPL-1.1 | Vector & PNG/SVG rendering |
| **pycairo** | LGPL-2.1-only OR MPL-1.1 | Python Cairo bindings |
| **GdkPixbuf / Graphene** | LGPL-2.1-or-later / MIT | Image loading & 2D geometry |
| **FreeType / Fontconfig** | FTL (or GPL-2.0-or-later) / MIT-like | Font rasterization & discovery |
| **libpng / zlib / libjpeg-turbo / WebP** | libpng / zlib / IJG+BSD / BSD-3-Clause | Image codec support |
| **MSYS2 / MinGW-w64 runtime** *(Windows only)* | ZPL-2.1 / LGPL-2.1+ / GPL-3.0+ w/ GCC Runtime Exception | C/C++ runtime DLLs |

## GPL / LGPL Redistribution Checklist
- Include full license texts for every bundled component in `licenses/`.
- Because Chalkboard itself is **GPL-3.0-or-later**, provide a written offer (or direct link to the exact tagged source archive on GitHub) covering Chalkboard and any GPL-licensed dependencies included in the bundle.
- Keep **LGPL** libraries dynamically linked (DLLs on Windows, dylibs on macOS) so end users can replace them if needed.
- Include the exact `OFL.txt` alongside `Shantell_Sans-Informal_Regular.ttf`.
