import importlib.util
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from sc_copilot.hud_profiles import Profiles


class ProfileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'data' / 'profiles.sqlite3'
        self.store = Profiles(self.path, 100, 80)

    def test_persistence_and_resolution(self):
        self.assertEqual(self.store.layouts(), {})
        self.assertFalse(self.path.exists())
        self.store.save('Hull', (1, 2, 30, 40), 2)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.save('hull', (0, 0, 50, 50), 1)
        other = Profiles(self.path, 200, 160)
        self.assertEqual(other.layouts(), {})
        other.save('Hull', (0, 0, 200, 160), 1)
        reopened = Profiles(self.path, 100, 80)
        self.assertEqual(reopened.layouts(), {'Hull': (1, 2, 30, 40, 2)})
        reopened.save('Hull', (0, 0, 50, 50), 0, replace=True)
        self.assertEqual(self.store.layouts()['Hull'], (0, 0, 50, 50, 0))
        reopened.delete('Hull')
        self.assertEqual(self.store.layouts(), {})
        self.assertIn('Hull', other.layouts())

    def test_invalid_profiles(self):
        for name, rect, mode in [('', (0,0,10,10), 0), ('A', (0,0,101,80), 0),
                                 ('B', (-1,0,2,2), 1), ('C', (0,0,10,10), 3)]:
            with self.assertRaises(ValueError):
                self.store.save(name, rect, mode)

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt required')
    def test_apply_and_delete(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QScrollArea, QPushButton
        from PySide6.QtGui import QImage
        from PySide6.QtCore import QRect
        from sc_copilot import assisted_review as ui
        app = QApplication.instance() or QApplication([])
        window = QWidget()
        layout = QVBoxLayout(window)
        area = QScrollArea(window)
        image = QImage(100, 80, QImage.Format.Format_RGB32)
        image.fill(0)
        picture = ui.RegionLabel(image)
        area.setWidget(picture)
        mode = ui.PageComboBox(window)
        mode.addItems(['Original', 'Boost', 'Invert'])
        scans = []
        with patch.object(ui, 'DATA', self.path.parent):
            ui.profile_controls(layout, picture, mode, area, lambda: scans.append(picture.region))
        buttons = {b.text(): b for b in window.findChildren(QPushButton)}
        rect = QRect(10, 10, 30, 40)
        picture.select_region(rect)
        mode.setCurrentIndex(2)
        with patch.object(ui.QInputDialog, 'getText', return_value=('Hull', True)):
            buttons['Save as…'].click()
        picture.reset()
        mode.setCurrentIndex(0)
        buttons['Apply'].click()
        self.assertEqual(scans, [rect])
        self.assertEqual(mode.currentIndex(), 2)
        with patch.object(ui.QMessageBox, 'question', return_value=ui.QMessageBox.StandardButton.Yes):
            buttons['Delete'].click()
        self.assertFalse(buttons['Apply'].isEnabled())
        window.deleteLater()
