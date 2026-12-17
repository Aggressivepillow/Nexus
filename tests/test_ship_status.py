import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt required')
class ShipStatusTests(unittest.TestCase):
    def test_refresh_expiration_and_switch(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication, QWidget
        from sc_copilot.ship_status import ShipStatus
        from sc_copilot.manual_awareness import ManualAwareness
        from sc_copilot.hud_history import HudHistory
        app=QApplication.instance() or QApplication([])
        owner=QWidget()
        owner.choose_history_ship=lambda:None
        owner.enter_manual_reading=lambda:None
        owner.hud_history=HudHistory()
        owner.manual_awareness=store=ManualAwareness()
        owner.hud_history.record({'shield_pct':90})
        owner.hud_history.record({'hull_pct':0})
        owner.hud_history.record({'shield_pct':60})
        for stamp in (0,5,10):
            store.update('shield_pct',60-stamp,stamp)
        store.update('quantum_fuel_pct',0,10)
        store.update('environment_breathable',False,10)
        panel=ShipStatus(owner)
        try:
            with patch('sc_copilot.ship_status.monotonic',return_value=10):
                panel.show()
                app.processEvents()
                self.assertTrue(panel.timer.isActive())
                self.assertIn('Atmosphere',panel.alerts.text())
                self.assertIn('could reach 25%',panel.alerts.text())
                self.assertEqual(len(store.new_warnings(10)),3)
                bar,age,chart,delta=panel.rows['shield_pct']
                self.assertEqual(bar.text(),'50%')
                self.assertEqual(chart.values,(90,None,60))
                self.assertIn('-30 pp',delta.text())
                self.assertEqual(panel.rows['hull_pct'][0].text(),'Unknown')
                self.assertEqual(panel.rows['quantum_fuel_pct'][0].text(),'0%')
                self.assertFalse(panel.grab().isNull())
            with patch('sc_copilot.ship_status.monotonic',return_value=131):
                panel.refresh()
                self.assertEqual(bar.text(),'Expired')
                self.assertEqual(age.text(),'—')
                self.assertIn('No warnings',panel.alerts.text())
                self.assertEqual(chart.values,(90,None,60))
            with tempfile.TemporaryDirectory() as d:
                owner.hud_history=HudHistory(Path(d)/'hud.db','New ship')
                store.clear()
                panel.refresh()
                self.assertEqual(panel.ship.text(),'New ship')
                self.assertEqual(chart.values,())
                self.assertEqual(bar.text(),'Unknown')
                self.assertEqual(delta.text(),'—')
        finally:
            panel.close()
            self.assertFalse(panel.timer.isActive())
            owner.close()
