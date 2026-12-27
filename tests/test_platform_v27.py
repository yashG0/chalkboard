# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-platform portability tests for v2.7.0 Phase 1."""

from pathlib import Path
import unittest

from chalkboard.platform import (
    candidate_font_dirs,
    format_shortcut,
    is_linux,
    is_macos,
    is_windows,
    platform_name,
    primary_accel,
    user_config_dir,
    user_data_dir,
)


class TestPlatformModule(unittest.TestCase):
    def test_platform_detection(self):
        self.assertEqual(platform_name('linux'), 'linux')
        self.assertTrue(is_linux('linux'))
        self.assertEqual(platform_name('win32'), 'windows')
        self.assertTrue(is_windows('msys'))
        self.assertEqual(platform_name('darwin'), 'macos')
        self.assertTrue(is_macos('darwin'))

    def test_linux_preserves_existing_xdg_paths(self):
        home = Path('/home/tester')
        self.assertEqual(
            user_data_dir(sys_platform='linux', env={}, home=home),
            home / '.local' / 'share' / 'chalkboard',
        )
        self.assertEqual(
            user_data_dir(sys_platform='linux', env={'XDG_DATA_HOME': '/custom/data'}, home=home),
            Path('/custom/data/chalkboard'),
        )
        self.assertEqual(
            user_config_dir(sys_platform='linux', env={}, home=home),
            home / '.config' / 'chalkboard',
        )
        self.assertEqual(
            user_config_dir(sys_platform='linux', env={'XDG_CONFIG_HOME': '/custom/cfg'}, home=home),
            Path('/custom/cfg/chalkboard'),
        )

    def test_windows_and_macos_native_paths(self):
        home = Path('/Users/tester')
        self.assertEqual(
            user_data_dir(sys_platform='win32', env={'APPDATA': r'C:\Users\t\AppData\Roaming'}, home=home),
            Path(r'C:\Users\t\AppData\Roaming') / 'Chalkboard',
        )
        self.assertEqual(
            user_config_dir(sys_platform='win32', env={'APPDATA': r'C:\Users\t\AppData\Roaming'}, home=home),
            Path(r'C:\Users\t\AppData\Roaming') / 'Chalkboard',
        )
        self.assertEqual(
            user_data_dir(sys_platform='win32', env={}, home=home),
            home / 'AppData' / 'Roaming' / 'Chalkboard',
        )
        self.assertEqual(
            user_data_dir(sys_platform='darwin', env={}, home=home),
            home / 'Library' / 'Application Support' / 'Chalkboard',
        )
        self.assertEqual(
            user_config_dir(sys_platform='darwin', env={}, home=home),
            home / 'Library' / 'Application Support' / 'Chalkboard',
        )

    def test_shortcuts_use_command_on_macos_and_ctrl_elsewhere(self):
        self.assertEqual(primary_accel('s'), '<Primary>s')
        self.assertEqual(primary_accel('s', shift=True), '<Primary><Shift>s')
        self.assertEqual(format_shortcut('Z', sys_platform='darwin'), '⌘Z')
        self.assertEqual(format_shortcut('Z', shift=True, sys_platform='darwin'), '⇧⌘Z')
        self.assertEqual(format_shortcut('Z', sys_platform='linux'), 'Ctrl+Z')
        self.assertEqual(format_shortcut('Z', shift=True, sys_platform='win32'), 'Ctrl+Shift+Z')

    def test_shortcuts_dialog_uses_primary_not_control(self):
        ui = (Path(__file__).resolve().parent.parent / 'src' / 'shortcuts-dialog.ui').read_text(encoding='utf-8')
        self.assertNotIn('&lt;Control&gt;', ui)
        self.assertIn('&lt;Primary&gt;z', ui)
        self.assertIn('Database (Cylinder)', ui)

    def test_candidate_font_dirs_include_source_fonts(self):
        for plat in ('linux', 'win32', 'darwin'):
            dirs = candidate_font_dirs(sys_platform=plat, env={})
            self.assertTrue(any(d.name == 'fonts' and (d / 'Shantell_Sans-Informal_Regular.ttf').is_file() for d in dirs))


class TestBundledDrawFontLoaded(unittest.TestCase):
    def test_pango_actually_resolves_shantell_sans_informal(self):
        from chalkboard.canvas.fonts import (
            describe_pango_font_env,
            ensure_bundled_fonts,
            verify_font_available,
        )

        registered = ensure_bundled_fonts()
        self.assertTrue(
            any('Shantell_Sans-Informal_Regular.ttf' in p for p in registered),
            f'Bundled Draw font was not registered: {registered}',
        )
        # Prove Pango exposes the exact font family (not a silent fallback to Sans)
        self.assertTrue(
            verify_font_available('Shantell Sans Informal'),
            f'Pango font map does not expose "Shantell Sans Informal" ({describe_pango_font_env()})',
        )


if __name__ == '__main__':
    unittest.main()
