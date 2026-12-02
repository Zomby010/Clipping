#!/usr/bin/env python3
"""Clipping Downloader: download videos into your own folder and keep them.
Run:  python clipping_downloader.py  [link]"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import tkinter  # noqa: F401
except ImportError:
    sys.exit(
        "Clipping Downloader needs Tk. On Ubuntu run:  sudo apt install python3-tk\n"
        "then start the app again."
    )

from clipping.gui.downloader_app import main

if __name__ == "__main__":
    main()
