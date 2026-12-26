# main.py
#
# Copyright 2026 Yash Gaurkar
#
# SPDX-License-Identifier: GPL-3.0-or-later

import sys

from .app import ChalkboardApplication


def main(version, pkgdatadir=None):
    """The application's entry point."""
    app = ChalkboardApplication(version=version, pkgdatadir=pkgdatadir)
    return app.run(sys.argv)
