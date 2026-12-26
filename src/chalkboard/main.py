# main.py
#
# Copyright 2026 Yash Gaurkar
#
# SPDX-License-Identifier: GPL-3.0-or-later

import sys

from .app import ChalkboardApplication


def main(version):
    """The application's entry point."""
    app = ChalkboardApplication(version=version)
    return app.run(sys.argv)
