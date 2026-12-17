import importlib.util
import os
import unittest
from unittest.mock import patch, Mock
from sc_copilot.hud_history import HudHistory, LIMIT, show_history
from sc_copilot.manual_awareness import ManualAwareness, TTL


class HistoryTests(unittest.TestCase):
    def test_gaps_and_net(self):
        h=HudHistory()
        h.record({'shield_pct':80,'quantum_fuel_pct':50})
        h.record({'shield_pct':0,'hull_pct':99})
        h.record({'shield_pct':90,'hydrogen_fuel_pct':100,'quantum_fuel_pct':35})
        self.assertEqual(h.rows()[0][1:],['90% (+90 pp)','—','100%','35% (-15 pp)'])
        self.assertIn('Shield 80% → 90% (+10 pp)',h.summary())
        self.assertIn('Quantum fuel 50% → 35% (-15 pp)',h.summary())
        self.assertNotIn('Hull',h.summary())

    def test_limit_and_reset(self):
        h=HudHistory()
        h.record({})
        h.record({'environment_breathable':True})
        self.assertEqual(h.rows(),[])
        for bad in (True,101,-1,'1'):
            with self.assertRaises(ValueError):h.record({'shield_pct':bad})
        h.record({'hull_pct':50})
        for _ in range(LIMIT):h.record({'hull_pct':25})
        self.assertEqual(len(h.rows()),LIMIT)
        self.assertEqual(h.rows()[-1][2],'25%')
        self.assertIn('(+0 pp)',h.summary())
        h.clear()
        self.assertEqual(h.rows(),[])

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_confirm_expire_and_clear(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QDialog,QTableWidget,QPushButton,QMessageBox
        from sc_copilot.desktop import Window
        app=QApplication.instance() or QApplication([])
        w=Mock(closing=False,manual_awareness=ManualAwareness(),hud_history=HudHistory())
        w.operating_mode.currentIndex.return_value=1
        prepared=Mock()
        prepared.present.side_effect=[{}, {'shield_pct':55}]
        Window.open_hud_review(w,prepared=prepared)
        self.assertFalse(w.hud_history.rows())
        Window.open_hud_review(w,prepared=prepared)
        stamp=w.manual_awareness.values['shield_pct'][1]
        self.assertEqual(w.manual_awareness.fresh(stamp+TTL+1),{})
        def inspect(dialog):
            table=dialog.findChild(QTableWidget)
            self.assertEqual(table.item(0,1).text(),'55%')
            next(b for b in dialog.findChildren(QPushButton) if b.text()=='Clear history').click()
            self.assertEqual(table.rowCount(),0)
        with patch.object(QDialog,'exec',inspect),patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
            show_history(None,w.hud_history)
        self.assertFalse(w.hud_history.rows())
        self.assertEqual(w.manual_awareness.values['shield_pct'],(55,stamp))
        w.hud_history.record({'shield_pct':40})
        Window.clear_manual_readings(w)
        self.assertFalse(w.hud_history.rows())
        self.assertFalse(w.manual_awareness.values)


class ShipHistoryTests(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'data'/'hud-history.sqlite3'

    def test_restart_and_isolation(self):
        from sc_copilot.hud_history import ShipStore
        a=HudHistory(self.path,'  Zeus   One ')
        a.record({'shield_pct':85,'hull_pct':95})
        b=HudHistory(self.path,'Zeus Two')
        self.assertFalse(b.rows())
        b.record({'shield_pct':20})
        again=HudHistory(self.path,'zeus ONE')
        self.assertEqual(again.rows(),a.rows())
        again.record({'shield_pct':65})
        self.assertIn('(-20 pp)',again.summary())
        self.assertEqual(len(ShipStore(self.path).ships()),2)
        again.clear()
        self.assertEqual(ShipStore(self.path).ships(),['Zeus Two'])
        self.assertFalse(HudHistory(self.path,'Zeus One').rows())
        self.assertEqual(HudHistory(self.path,'Zeus Two').rows(),b.rows())

    def test_retention(self):
        h=HudHistory(self.path,'Ship')
        for i in range(LIMIT+1):h.record({'hull_pct':i})
        restored=HudHistory(self.path,'Ship')
        self.assertEqual(restored.rows()[-1][2],'1%')
        self.assertEqual(len(restored.rows()),LIMIT)
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM reviews').fetchone()[0],LIMIT)

    def test_session_and_storage_error(self):
        h=HudHistory(self.path,'')
        h.record({'shield_pct':20})
        self.assertFalse(self.path.exists())
        with self.assertRaises(ValueError):HudHistory(self.path,'x'*65)
        self.path.parent.mkdir()
        self.path.write_bytes(b'unreadable')
        with self.assertRaises(OSError):HudHistory(self.path,'Ship')
        self.assertEqual(self.path.read_bytes(),b'unreadable')

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_ship_switch(self):
        from sc_copilot import desktop
        w=Mock(manual_awareness=ManualAwareness(),session_history=HudHistory())
        w.hud_history=w.session_history
        w.manual_awareness.update('shield_pct',35,0)
        with patch.object(desktop,'DATA',self.path.parent),patch.object(desktop.QInputDialog,'getItem',side_effect=[('A',True),('B',True),('A',True),('',True)]):
            desktop.Window.choose_history_ship(w)
            self.assertFalse(w.manual_awareness.values)
            w.hud_history.record({'shield_pct':65})
            desktop.Window.choose_history_ship(w)
            self.assertFalse(w.hud_history.rows())
            desktop.Window.choose_history_ship(w)
            self.assertEqual(w.hud_history.rows()[0][1],'65%')
            self.assertFalse(w.manual_awareness.values)
            desktop.Window.choose_history_ship(w)
            self.assertIs(w.hud_history,w.session_history)
            self.assertEqual(w.stop_screenshot_watch.call_count,4)
