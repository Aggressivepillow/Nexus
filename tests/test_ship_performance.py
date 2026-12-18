import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from contextlib import closing

from sc_copilot.hud_history import HudHistory, ShipStore


class PerformanceTests(unittest.TestCase):
    def test_gaps_recovery_and_totals(self):
        h=HudHistory()
        for shield,hull,fuel in [(90,100,80),(50,95,60),(80,90,100),(70,88,70)]:
            h.record(dict(shield_pct=shield,hull_pct=hull,hydrogen_fuel_pct=fuel))
        h.record(dict(quantum_fuel_pct=75))
        h.record(dict(quantum_fuel_pct=70,shield_pct=0,hydrogen_fuel_pct=0))
        report=h.performance()
        for text in ('Shield 40 pp','Hull 5 pp','Hydrogen fuel 50 pp','Quantum fuel 5 pp'):
            self.assertIn(text,report)
        from types import SimpleNamespace
        from sc_copilot.ship_voice import parse,selection_response
        reply=selection_response(SimpleNamespace(hud_history=h),None,None,parse('Report ship performance'))
        self.assertIn('Hull 5 percentage points',reply)
        h.clear()
        self.assertNotIn('Latest session',h.performance())

    def test_restart_and_switch(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'test.db'
            for values in [(100,95),(30,20)]:
                h=HudHistory(path,'Ship')
                for v in values:h.record({'quantum_fuel_pct':v})
            report=HudHistory(path,'Ship').performance()
            self.assertIn('Latest session — Quantum fuel 10 pp',report)
            self.assertIn('Previous session — Quantum fuel 5 pp',report)
            self.assertIn('Across 2 sessions — Quantum fuel 15 pp',report)
            self.assertNotIn('Latest session',HudHistory(path,'Other').performance())

    def test_gap(self):
        t=datetime(2026,1,1)
        h=HudHistory()
        with patch('sc_copilot.hud_history.datetime') as clock:
            clock.now.side_effect=[t,t+timedelta(minutes=31),t+timedelta(minutes=32)]
            for v in (99,30,29):h.record({'hull_pct':v})
        self.assertIn('Across 2 sessions — Hull 1 pp',h.performance())

    def test_old_database(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'old.db'
            with closing(sqlite3.connect(path)) as db,db:
                db.execute('CREATE TABLE reviews(id INTEGER PRIMARY KEY,ship,label,confirmed,shield,hull,hydrogen,quantum)')
                for v in (99,12):
                    db.execute("INSERT INTO reviews(ship,label,confirmed,hull) VALUES('test','Test','2026-01-01',?)",(v,))
            h=HudHistory(path,'Test')
            self.assertEqual(len(h.rows()),2)
            self.assertNotIn('87 pp',h.performance())
            for v in (60,55):h.record({'hull_pct':v})
            self.assertIn('Hull 5 pp',h.performance())
            self.assertEqual(len(ShipStore(path).load('Test')),4)
