"""Nexus uses Qt Widgets, not QML pages. Keep the binding and its DLLs only.

The default hook also pulls in every optional QML plugin, including unused
Quick 3D and Charts modules. WebEngineWidgets supplies the browser view.
"""
from PyInstaller.utils.hooks.qt import add_qt6_dependencies

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
# Developer-only QML profilers also pull in Quick 3D utilities.
binaries = [(src, dest) for src, dest in binaries if 'qmltooling' not in dest.lower()]
