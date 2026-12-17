import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sc_copilot.ship_voice import parse, respond
from sc_copilot.game_input_policy import background_allowed
from sc_copilot.manual_awareness import ManualAwareness, DEFAULT_LIMITS, load_limits
from sc_copilot.hud_history import HudHistory
from sc_copilot.warning_presets import PRESETS, selected


class ShipVoiceTests(unittest.TestCase):
    def test_exact_presets_and_gate(self):
        for name in PRESETS:
            phrase='Use '+name+' warning preset.'
            self.assertEqual(parse(phrase),('set',name))
            self.assertTrue(background_allowed(phrase,(),assisted=False))
            self.assertFalse(background_allowed(phrase,('uncertain',),assisted=False))
            self.assertFalse(background_allowed(phrase,(),assisted=True))
        for phrase in ('use combat warning preset and fire','use combat','set warning preset to random',
                       'use combat warning preset\n','report ship status for ../private'):
            self.assertIsNone(parse(phrase))
            self.assertFalse(background_allowed(phrase,(),assisted=False))

    def test_current_and_historical(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'history.sqlite3'
            store=ManualAwareness()
            store.update('shield_pct',20,10)
            history=HudHistory(path,'Zeus One')
            history.record({'shield_pct':88})
            def reply(text,now=11):
                return respond(parse(text),store,'Titan',None,path,now)
            self.assertIn('20%',reply('Report ship status'))
            self.assertIn('Titan',reply('report ship status for Titan'))
            self.assertIn('No current reports',reply('report ship status',131))
            report=reply('Report ship status for Zeus One.')
            self.assertIn('Historical screenshot',report)
            self.assertIn('88%',report)
            self.assertNotIn('20%,',report)
            self.assertIn('No saved',reply('report ship status for Other'))
            self.assertEqual(store.values,{'shield_pct':(20,10)})
            self.assertIn('Everyday flight',reply('report warning preset'))

    def test_no_ship(self):
        store=ManualAwareness()
        self.assertIn('Select a HUD ship',respond(parse('use combat warning preset'),store,'',None,None,0))
        self.assertEqual(store.limits,DEFAULT_LIMITS)

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_desktop_commands(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QSettings
        from types import SimpleNamespace
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d,patch.object(desktop,'DATA',Path(d)):
            owner=SimpleNamespace(manual_awareness=ManualAwareness(),hud_history=SimpleNamespace(ship='Zeus'))
            def send(text):return desktop.Window.hud_command(owner,text)
            self.assertIn('applied to Zeus',send('Switch to combat warning preset'))
            settings=QSettings(str(Path(d)/'ship-status.ini'),QSettings.Format.IniFormat)
            self.assertEqual(selected(settings,'Zeus'),PRESETS['Combat'])
            self.assertIsNone(selected(settings,'Other'))
            self.assertEqual(load_limits(settings),DEFAULT_LIMITS)
            self.assertIn('Combat',send('Report warning preset'))
            self.assertIn('Shared limits',send('Use shared warning limits'))
            self.assertIsNone(selected(settings,'Zeus'))
            self.assertEqual(owner.manual_awareness.limits,DEFAULT_LIMITS)
            self.assertIn('recorded',send('report hull 80 percent'))
            self.assertIn('80%',send('report ship status'))
