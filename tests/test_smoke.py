# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

import chalkboard
from chalkboard import config, core, canvas, hud, io


class TestProjectFoundation(unittest.TestCase):
    def test_package_layout(self):
        self.assertIsNotNone(chalkboard)
        self.assertIsNotNone(core)
        self.assertIsNotNone(canvas)
        self.assertIsNotNone(hud)
        self.assertIsNotNone(io)

    def test_config_constants(self):
        self.assertEqual(config.APP_ID, 'me.yashgaurkar.Chalkboard')
        self.assertEqual(config.RESOURCE_BASE_PATH, '/me/yashgaurkar/Chalkboard')
        self.assertEqual(config.APP_NAME, 'Chalkboard')
        self.assertEqual(config.APP_VERSION, '0.9.1-rc.1')


if __name__ == '__main__':
    unittest.main()
