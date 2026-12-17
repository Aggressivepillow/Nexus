import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import warning_presets as presets
from sc_copilot.manual_awareness import ManualAwareness, DEFAULT_LIMITS, load_limits


class Settings(dict):
    value = dict.get
    allKeys = dict.keys
    setValue = dict.__setitem__
    remove = dict.pop
    def sync(self):pass


class PresetTests(unittest.TestCase):
    def test_preset_limits(self):
        self.assertEqual(len(presets.PRESETS),5)
        for name,limits in presets.PRESETS.items():
            self.assertEqual(presets.preset_name(limits),name)
            store=ManualAwareness(limits)
            for key,value in limits.items():
                store.update(key,value,10)
            self.assertEqual(len(store.warnings(10)),4)

    def test_independent_and_inherited(self):
        settings=Settings()
        combat=presets.PRESETS['Combat']
        mining=presets.PRESETS['Mining']
        presets.save(settings,'A/B',combat)
        presets.save(settings,'A',mining)
        presets.save(settings,'',presets.PRESETS['Hauling'])
        self.assertEqual(presets.selected(settings,' a/B '),combat)
        self.assertEqual(presets.selected(settings,'A'),mining)
        self.assertIsNone(presets.selected(settings,'Other'))
        self.assertEqual(presets.save(settings,'A',mining,True),presets.PRESETS['Hauling'])
        self.assertEqual(presets.ships(settings),['A/B'])
        self.assertEqual(load_limits(settings),presets.PRESETS['Hauling'])
        settings[presets.ship_key('A/B')]='broken'
        self.assertIsNone(presets.selected(settings,'A/B'))
        self.assertFalse(presets.ships(settings))

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_select_save_switch_restore(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QWidget,QDialog,QComboBox,QSpinBox
        from sc_copilot import desktop
        from sc_copilot.ship_status import ShipStatus
        from sc_copilot.hud_history import HudHistory
        app=QApplication.instance() or QApplication([])
        owner=QWidget()
        owner.choose_history_ship=lambda:desktop.Window.choose_history_ship(owner)
        owner.enter_manual_reading=lambda:None
        owner.stop_screenshot_watch=lambda:None
        owner.ship_button=desktop.QPushButton(owner)
        owner.hud_history=owner.session_history=HudHistory()
        owner.manual_awareness=ManualAwareness()
        def choose(dialog):
            selector=dialog.findChild(QComboBox,'warningPreset')
            selector.setCurrentText(selection)
            if selection=='Exploration':
                dialog.findChild(QSpinBox,'shield_pct').setValue(45)
                self.assertEqual(selector.currentText(),'Custom')
            return QDialog.DialogCode.Accepted
        with tempfile.TemporaryDirectory() as d,patch.object(desktop,'DATA',Path(d)),patch.object(
                desktop.QInputDialog,'getItem',side_effect=[('First',True),('Second',True),('first',True)]):
            panel=ShipStatus(owner,Path(d)/'ship-status.ini')
            try:
                with patch.object(QDialog,'exec',choose):
                    owner.choose_history_ship()
                    selection='Exploration'
                    panel.edit_thresholds()
                    custom=dict(presets.PRESETS['Exploration'],shield_pct=45)
                    self.assertEqual(owner.manual_awareness.limits,custom)
                    owner.choose_history_ship()
                    self.assertEqual(owner.manual_awareness.limits,DEFAULT_LIMITS)
                    selection='Combat'
                    panel.edit_thresholds()
                    owner.choose_history_ship()
                    self.assertEqual(owner.manual_awareness.limits,custom)
                    selection=presets.SHARED
                    panel.edit_thresholds()
                    self.assertEqual(owner.manual_awareness.limits,DEFAULT_LIMITS)
                    self.assertEqual(presets.ships(panel.settings),['Second'])
            finally:
                panel.close()
                owner.close()
