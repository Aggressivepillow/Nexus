import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from sc_copilot.manual_awareness import DEFAULT_LIMITS,ManualAwareness,load_limits,voice_response

CUSTOM=dict(shield_pct=40,hull_pct=65,hydrogen_fuel_pct=30,quantum_fuel_pct=15)


class LimitTests(unittest.TestCase):
    def test_independent_limits_and_priority(self):
        store=ManualAwareness(CUSTOM)
        for key,value in CUSTOM.items():
            store.update(key,value+1,0)
        self.assertFalse(store.warnings(0))
        for key,value in CUSTOM.items():
            store.update(key,value,10)
        self.assertEqual({r[1] for r in store.warnings(10)},set(CUSTOM))
        self.assertEqual(len(store.new_warnings(10)),4)
        store.set_limits(dict(CUSTOM,hull_pct=60))
        self.assertFalse(store.new_warnings(10))
        store.update('quantum_fuel_pct',10,11)
        self.assertEqual(store.warnings(11)[0][2],'critical')
        store.clear()
        self.assertEqual(store.limits,dict(CUSTOM,hull_pct=60))
        self.assertIn('Verify condition',voice_response(store,'report shields 38 percent',12))

    def test_recalculate_forecasts(self):
        s=ManualAwareness()
        for t in (0,30,60):
            s.update('hydrogen_fuel_pct',40-t//15,t)
            s.update('quantum_fuel_pct',30-t//15,t)
            s.update('shield_pct',55-t//10,t)
            s.update('hull_pct',80-t//10,t)
        s.set_limits(CUSTOM)
        self.assertIn('30% in about 1.5 min',s.report(60))
        self.assertIn('15% in about 2.8 min',s.report(60))
        self.assertEqual(s.estimate('shield_pct',60).threshold,40)
        self.assertEqual(s.estimate('hull_pct',60).threshold,65)
        s.set_limits(dict(CUSTOM,shield_pct=48))
        self.assertIn('reach 48%',s.report(60))
        s.set_limits(dict(CUSTOM,shield_pct=50))
        self.assertEqual(s.warnings(60)[0][2],'low')

    def test_invalid_settings(self):
        settings=Mock()
        settings.value.side_effect=lambda name: {'warnings/shield_pct':'32',
            'warnings/hull_pct':True,'warnings/hydrogen_fuel_pct':10,'warnings/quantum_fuel_pct':'9000'}.get(name)
        self.assertEqual(load_limits(settings),dict(DEFAULT_LIMITS,shield_pct=32))
        s=ManualAwareness()
        for bad in [False,0,101,10,11.2]:
            with self.assertRaises(ValueError):s.set_limits(dict(CUSTOM,quantum_fuel_pct=bad))
        self.assertEqual(s.limits,DEFAULT_LIMITS)

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_edit_cancel_and_restore(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QWidget,QDialog,QPushButton,QSpinBox
        from PySide6.QtCore import QSettings
        from sc_copilot.ship_status import ShipStatus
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
            def persisted():
                return load_limits(QSettings(str(path),QSettings.Format.IniFormat))
            def edit(dialog):
                for key,value in CUSTOM.items():
                    dialog.findChild(QSpinBox,key).setValue(value)
                return QDialog.DialogCode.Accepted
            def reset(dialog):
                next(b for b in dialog.findChildren(QPushButton) if b.text()=='Restore defaults').click()
                return decision
            try:
                with patch.object(QDialog,'exec',edit):
                    panel.edit_thresholds()
                self.assertEqual(persisted(),CUSTOM)
                with patch.object(QDialog,'exec',reset):
                    decision=QDialog.DialogCode.Rejected
                    panel.edit_thresholds()
                    self.assertEqual(persisted(),CUSTOM)
                    self.assertEqual(owner.manual_awareness.limits,CUSTOM)
                    decision=QDialog.DialogCode.Accepted
                    panel.edit_thresholds()
                    self.assertEqual(persisted(),DEFAULT_LIMITS)
            finally:
                panel.close()
                owner.close()
