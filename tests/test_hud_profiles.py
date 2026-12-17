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

    def test_scoped_profiles_and_legacy_copy(self):
        # Recreate the previous database without a ship_regions table.
        self.path.parent.mkdir()
        from contextlib import closing
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE regions(screen_w INTEGER,screen_h INTEGER,
                name TEXT COLLATE NOCASE,x INTEGER,y INTEGER,w INTEGER,h INTEGER,mode INTEGER,
                PRIMARY KEY(screen_w,screen_h,name))""")
            db.execute("INSERT INTO regions VALUES(100,80,'Hull',1,2,30,40,1)")
        a=Profiles(self.path,100,80,'Zeus One')
        b=Profiles(self.path,100,80,'Zeus Two')
        self.assertEqual(a.layouts(),{})
        a.save('Hull',(0,0,20,20),2)
        b.save('Hull',(5,5,10,10),0)
        self.store.save('Fuel',(2,3,20,30),1)
        self.assertEqual(a.copy_shared(),1)
        self.assertEqual(a.copy_shared(),0)
        self.assertEqual(Profiles(self.path,100,80,' zeus  ONE ').layouts(),
                         {'Hull':(0,0,20,20,2),'Fuel':(2,3,20,30,1)})
        self.assertEqual(Profiles(self.path,200,160,'Zeus One').layouts(),{})
        self.assertEqual(Profiles.ships(self.path),['Zeus One','Zeus Two'])
        a.delete('Hull')
        self.assertEqual(b.layouts(),{'Hull':(5,5,10,10,0)})
        self.assertEqual(self.store.layouts()['Hull'],(1,2,30,40,1))
        a.delete('Fuel')
        self.assertEqual(Profiles.ships(self.path),['Zeus Two'])

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_ship_auto_scan(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication, QWidget
        from PySide6.QtGui import QImage
        from types import SimpleNamespace
        from sc_copilot import assisted_review as ui
        app=QApplication.instance() or QApplication([])
        parent=QWidget()
        parent.hud_history=SimpleNamespace(ship='A')
        root=self.path.parent
        root.mkdir()
        path=root/'hud.png'
        image=QImage(100,80,QImage.Format.Format_RGB32)
        image.fill(0)
        self.assertTrue(image.save(str(path)))
        for i,ship in enumerate(['','A','B']):
            Profiles(root/'hud-profiles.sqlite3',100,80,ship).save('Hull',(10*i,0,20,20),i)
        class Fake(ui.QProcess):
            def start(self,*args):pass
        with patch.object(ui,'DATA',root),patch.object(ui,'QProcess',Fake),patch.object(Path,'is_file',return_value=True),patch.dict(os.environ,{'ProgramFiles':str(root)}),patch.object(ui,'prepare',wraps=ui.prepare) as crop:
            for auto in [False,True]:
                review=ui.prepare_review(parent,path,auto_profiles=auto)
                self.assertEqual(crop.call_args.args[1].getRect(),(10,0,20,20))
                self.assertEqual(crop.call_args.args[2],1)
                review.discard()
            self.assertEqual(crop.call_count,2)
        parent.deleteLater()
