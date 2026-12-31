pkgdatadir = get_option('prefix') / get_option('datadir') / meson.project_name()
moduledir = pkgdatadir / 'chalkboard'
gnome = import('gnome')

gnome.compile_resources('chalkboard',
  'chalkboard.gresource.xml',
  gresource_bundle: true,
  install: true,
  install_dir: pkgdatadir,
)

python = import('python')

conf = configuration_data()
conf.set('PYTHON', python.find_installation('python3').full_path())
conf.set('VERSION', meson.project_version())
conf.set('localedir', get_option('prefix') / get_option('localedir'))
conf.set('pkgdatadir', pkgdatadir)

configure_file(
  input: 'chalkboard.in',
  output: 'chalkboard',
  configuration: conf,
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'rwxr-xr-x'
)

chalkboard_sources = [
  'chalkboard/__init__.py',
  'chalkboard/app.py',
  'chalkboard/config.py',
  'chalkboard/main.py',
  'chalkboard/platform.py',
  'chalkboard/window.py',
]

install_data(chalkboard_sources, install_dir: moduledir)

chalkboard_core_sources = [
  'chalkboard/core/__init__.py',
  'chalkboard/core/camera.py',
  'chalkboard/core/changes.py',
  'chalkboard/core/document.py',
  'chalkboard/core/fractional_index.py',
  'chalkboard/core/freehand.py',
  'chalkboard/core/geometry.py',
  'chalkboard/core/history.py',
  'chalkboard/core/hit_test.py',
  'chalkboard/core/interaction.py',
  'chalkboard/core/math.py',
  'chalkboard/core/rough.py',
  'chalkboard/core/shape.py',
  'chalkboard/core/snapping.py',
  'chalkboard/core/spatial.py',
  'chalkboard/core/style.py',
]

install_data(chalkboard_core_sources, install_dir: moduledir / 'core')

chalkboard_canvas_sources = [
  'chalkboard/canvas/__init__.py',
  'chalkboard/canvas/fonts.py',
  'chalkboard/canvas/grid.py',
  'chalkboard/canvas/renderer.py',
  'chalkboard/canvas/text_overlay.py',
  'chalkboard/canvas/tools.py',
  'chalkboard/canvas/widget.py',
]

install_data(chalkboard_canvas_sources, install_dir: moduledir / 'canvas')

chalkboard_hud_sources = [
  'chalkboard/hud/__init__.py',
  'chalkboard/hud/export_dialog.py',
  'chalkboard/hud/inspector.py',
  'chalkboard/hud/preferences_dialog.py',
  'chalkboard/hud/status_pill.py',
  'chalkboard/hud/table_editor.py',
  'chalkboard/hud/toolbar.py',
  'chalkboard/hud/zoom_bar.py',
]

install_data(chalkboard_hud_sources, install_dir: moduledir / 'hud')

chalkboard_io_sources = [
  'chalkboard/io/__init__.py',
  'chalkboard/io/container.py',
  'chalkboard/io/json.py',
  'chalkboard/io/png.py',
  'chalkboard/io/svg.py',
]

install_data(chalkboard_io_sources, install_dir: moduledir / 'io')
