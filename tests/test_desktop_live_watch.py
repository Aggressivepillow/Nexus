"""Offscreen checks for the combat, situation, trade-from-here and travel watch wiring in the desktop window."""
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class DesktopLiveWatchTests(unittest.TestCase):
    def test_buttons_notices_and_trade_fill(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        from sc_copilot.live_telemetry import LiveState
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            self.addCleanup(w.close)
            w.review_combat_watch();self.assertIn('Combat watch is off',w.output.toPlainText())
            w.review_travel();self.assertIn('Travel watch is off',w.output.toPlainText())
            w.review_situation();self.assertIn('Telemetry:',w.output.toPlainText())
            here=('Stanton','Crusader','Grim HEX')
            now=time.time()
            with w.kb.connect() as db:
                db.execute('CREATE TABLE IF NOT EXISTS threat_reports (location TEXT PRIMARY KEY COLLATE NOCASE, level TEXT, note TEXT, observed REAL, expires REAL)')
                db.execute('INSERT INTO threat_reports VALUES (?,?,?,?,?)',('Grim HEX','high','Camped pads',now,now+600))
            w.live_state=LiveState(travel_alerts=True)
            # Explicit receipt times: Windows' monotonic clock can return the same value for back-to-back calls.
            t0=time.monotonic()-2
            w.live_state.update({'ship_class':'X','location_names':here,'crime_stat':0},t0)
            w.live_state.update({'ship_class':'X','location_names':here,'crime_stat':0},t0+0.5)
            notices=w.travel_notices()
            self.assertEqual(notices[0][0],2);self.assertIn('Grim HEX: high',notices[0][1])
            self.assertIn('Travel watch: Your threat report for Grim HEX',w.output.toPlainText())
            self.assertEqual(w.live_trade_command('/trade-here 4.5 | 10 | balance | 0 | 60'),'/trade-here 4.5 | 10 | balance | 0 | 60')
            w.live_worker=object()
            w.live_state.update({'ship_class':'X','location_names':here,'actor_uec_balance':900},t0+1)
            self.assertEqual(w.live_trade_command('/trade-here 4.5 | 10 | balance | 0 | 60'),'/trade-here 4.5 | 10 | 900 | 0 | 60 | Stanton > Crusader > Grim HEX')
            self.assertEqual(w.live_trade_command('hello'),'hello')
            w.live_state.update({'ship_class':'X','location_names':here,'actor_uec_balance':900,'quantum_fuel_pct':64.4},t0+1.5)
            self.assertEqual(w.live_trade_command('/trade-loop 4.5 | ship | balance | 0 | 60 | live | 10'),'/trade-loop 4.5 | ship | 900 | 0 | 60 | 64 | 10 | Stanton > Crusader > Grim HEX')
            w.live_worker=None
            self.assertFalse(w.travel_alerts.isChecked());self.assertTrue(w.combat_alerts.isChecked())   # on since 0.9.11


if __name__=='__main__':unittest.main()
