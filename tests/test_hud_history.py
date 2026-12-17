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
