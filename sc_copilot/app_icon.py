"""Nexus's own icon for the window, taskbar and tray. The pictures are drawn by scripts/build_icons.py."""
from PySide6.QtGui import QIcon

from . import icons_rc   # noqa: F401  registers the pictures

SIZES=(16,20,24,32,40,48,64,128,256)


def icon():
    result=QIcon()
    for size in SIZES:result.addFile(f':/nexus/app-{size}.png')
    return result
