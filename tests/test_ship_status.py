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
                self.assertIn('oxygen',panel.advice.text())
                panel.mission.setCurrentText('Mining')
                self.assertIn('refinery',panel.preflight.text())
                self.assertIn('0 of 9',panel.checklist_summary.text())
                panel.checklist_boxes['mining tools'].click()
                self.assertIn('1 of 9',panel.checklist_summary.text())
                panel.mission.setCurrentText('Combat')
                self.assertIn('0 of 10',panel.checklist_summary.text())
                self.assertTrue(panel.checklist_boxes['mining tools'].isHidden())
                panel.mission.setCurrentText('Mining')
                self.assertTrue(panel.checklist_boxes['mining tools'].isChecked())
                panel.reset_checklist()
                self.assertIn('0 of 9',panel.checklist_summary.text())
                self.assertIn('0 of 10',panel.postflight_summary.text())
                panel.postflight_boxes['ore unloading'].click()
                self.assertIn('1 of 10',panel.postflight_summary.text())
                self.assertIn('0 of 9',panel.checklist_summary.text())
                panel.mission.setCurrentText('Combat')
                self.assertIn('0 of 10',panel.postflight_summary.text())
                self.assertTrue(panel.postflight_boxes['ore unloading'].isHidden())
                panel.mission.setCurrentText('Mining')
                self.assertTrue(panel.postflight_boxes['ore unloading'].isChecked())
                panel.reset_postflight()
                self.assertIn('0 of 10',panel.postflight_summary.text())
                panel.lifecycle_buttons['prepare'].click()
                self.assertIn('Preparation',panel.lifecycle_status.text())
                self.assertFalse(panel.mission.isEnabled())
                panel.lifecycle_buttons['depart'].click()
                self.assertIn('Active',panel.lifecycle_status.text())
                panel.lifecycle_buttons['arrive'].click()
                self.assertIn('Postflight',panel.lifecycle_status.text())
                panel.lifecycle_buttons['complete'].click()
                self.assertIn('No active mission',panel.lifecycle_status.text())
                self.assertTrue(panel.mission.isEnabled())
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
                self.assertEqual(panel.mission.currentIndex(),0)
                self.assertEqual(chart.values,())
                self.assertEqual(bar.text(),'Unknown')
                self.assertEqual(delta.text(),'—')
        finally:
            panel.close()
            self.assertFalse(panel.timer.isActive())
            owner.close()

    def test_compact_roundtrip(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication, QWidget
        from PySide6.QtCore import Qt
        from sc_copilot.ship_status import ShipStatus
        from sc_copilot.manual_awareness import ManualAwareness
        from sc_copilot.hud_history import HudHistory
        app=QApplication.instance() or QApplication([])
        owner=QWidget()
        owner.choose_history_ship=lambda:None
        owner.enter_manual_reading=lambda:None
        owner.hud_history=HudHistory()
        owner.manual_awareness=store=ManualAwareness()
        for stamp in (0,5,10):
            store.update('shield_pct',60-stamp,stamp)
        store.update('hull_pct',0,10)
        panel=ShipStatus(owner)
        flag=Qt.WindowType.WindowStaysOnTopHint
        try:
            with patch('sc_copilot.ship_status.monotonic',return_value=10):
                panel.show()
                app.processEvents()
                width=panel.width()
                self.assertFalse(panel.windowFlags() & flag)
                panel.toggle.click()
                app.processEvents()
                self.assertTrue(panel.windowFlags() & flag)
                self.assertLess(panel.width(),width)
                self.assertTrue(panel.timer.isActive())
                self.assertTrue(panel.caption.isHidden())
                self.assertIn('Hull low',panel.alerts.text())
                self.assertIn('Shield falling',panel.alerts.text())
                self.assertIn('25%',panel.alerts.toolTip())
                bar,age,trace,_=panel.rows['shield_pct']
                self.assertTrue(trace.isHidden())
                self.assertEqual(bar.text(),'50%')
                self.assertEqual(age.text(),'0 s')
                self.assertFalse(panel.grab().isNull())
            with patch('sc_copilot.ship_status.monotonic',return_value=131):
                with patch.object(panel,'activateWindow') as activate,patch.object(panel,'raise_') as promote:
                    panel.refresh()
                    activate.assert_not_called()
                    promote.assert_not_called()
                self.assertEqual(bar.text(),'Expired')
                self.assertIn('No warnings',panel.alerts.text())
                panel.toggle.click()
                app.processEvents()
                self.assertFalse(panel.windowFlags() & flag)
                self.assertFalse(trace.isHidden())
                self.assertTrue(panel.timer.isActive())
                panel.toggle.click()
                self.assertTrue(panel.windowFlags() & flag)
        finally:
            panel.close()
            self.assertFalse(panel.timer.isActive())
            owner.close()

    def test_saved_views_and_screen_recovery(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication, QWidget
        from PySide6.QtCore import Qt, QSettings
        from sc_copilot.ship_status import ShipStatus
        from sc_copilot.manual_awareness import ManualAwareness
        from sc_copilot.hud_history import HudHistory
        app=QApplication.instance() or QApplication([])
        owner=QWidget()
        owner.choose_history_ship=lambda:None
        owner.enter_manual_reading=lambda:None
        owner.hud_history=HudHistory()
        owner.manual_awareness=ManualAwareness()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'ship-status.ini'
            panel=ShipStatus(owner,path)
            try:
                panel.show()
                app.processEvents()
                panel.opacity_input.setValue(85)
                panel.toggle.click()
                app.processEvents()
                self.assertEqual(panel.opacity_input.value(),100)
                panel.opacity_input.setValue(60)
                panel.resize(410,450)
                panel.place('Top left')
                app.processEvents()
                left=panel.x()
                panel.place('Bottom right')
                app.processEvents()
                self.assertGreater(panel.x(),left)
                panel.close()
                self.assertTrue(path.is_file())
                panel=ShipStatus(owner,path)
                panel.show()
                app.processEvents()
                self.assertTrue(panel.compact)
                self.assertTrue(panel.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
                self.assertEqual(panel.opacity_input.value(),60)
                self.assertEqual(panel.width(),410)
                self.assertGreater(panel.x(),left)
                panel.move(-30000,-30000)
                panel.ensure_reachable()
                app.processEvents()
                self.assertTrue(panel.screen().availableGeometry().contains(panel.frameGeometry().center()))
                panel.toggle.click()
                self.assertEqual(panel.opacity_input.value(),85)
                panel.reset_view()
                self.assertEqual(panel.opacity_input.value(),100)
                panel.close()
                settings=QSettings(str(path),QSettings.Format.IniFormat)
                settings.setValue('full/opacity','bad')
                settings.setValue('full/geometry','invalid')
                settings.sync()
                panel=ShipStatus(owner,path)
                self.assertFalse(panel.compact)
                self.assertEqual(panel.opacity_input.value(),100)
            finally:
                panel.close()
                owner.close()
