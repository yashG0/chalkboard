desktop_file = i18n.merge_file(
        input: 'me.yashgaurkar.Chalkboard.desktop.in',
       output: 'me.yashgaurkar.Chalkboard.desktop',
         type: 'desktop',
       po_dir: '../po',
      install: true,
  install_dir: get_option('datadir') / 'applications'
)

desktop_utils = find_program('desktop-file-validate', required: false)
if desktop_utils.found()
  test('Validate desktop file', desktop_utils, args: [desktop_file])
endif

appstream_file = i18n.merge_file(
        input: 'me.yashgaurkar.Chalkboard.metainfo.xml.in',
       output: 'me.yashgaurkar.Chalkboard.metainfo.xml',
       po_dir: '../po',
      install: true,
  install_dir: get_option('datadir') / 'metainfo'
)

appstreamcli = find_program('appstreamcli', required: false, disabler: true)
test('Validate appstream file', appstreamcli,
     args: ['validate', '--no-net', '--explain', appstream_file])

install_data('me.yashgaurkar.Chalkboard.gschema.xml',
  install_dir: get_option('datadir') / 'glib-2.0' / 'schemas'
)

install_data('me.yashgaurkar.Chalkboard.xml',
  install_dir: get_option('datadir') / 'mime' / 'packages'
)

install_data(
  [
    'fonts/Shantell_Sans-Informal_Regular.ttf',
    'fonts/OFL.txt',
  ],
  install_dir: get_option('datadir') / 'chalkboard' / 'fonts',
)

compile_schemas = find_program('glib-compile-schemas', required: false, disabler: true)
test('Validate schema file',
     compile_schemas,
     args: ['--strict', '--dry-run', meson.current_source_dir()])


service_conf = configuration_data()
service_conf.set('bindir', get_option('prefix') / get_option('bindir'))
configure_file(
  input: 'me.yashgaurkar.Chalkboard.service.in',
  output: 'me.yashgaurkar.Chalkboard.service',
  configuration: service_conf,
  install_dir: get_option('datadir') / 'dbus-1' / 'services'
)

subdir('icons')
