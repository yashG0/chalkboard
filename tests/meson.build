python3 = import('python').find_installation('python3')

test_env = environment()
test_env.set('PYTHONPATH', meson.project_source_root() / 'src')

test(
  'Unit tests',
  python3,
  args: ['-m', 'unittest', 'discover', '-s', meson.current_source_dir(), '-v'],
  env: test_env,
)
