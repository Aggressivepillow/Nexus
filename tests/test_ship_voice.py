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
            owner=SimpleNamespace(crew=SimpleNamespace(denied=lambda skill:None),manual_awareness=ManualAwareness(),hud_history=SimpleNamespace(ship='Zeus'))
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

class ShipSelectionTests(unittest.TestCase):
    def test_gate(self):
        for text in ['select ship Zeus One','switch to ship Titan','switch ship to Titan',
                     'list saved ships','which ship is selected?']:
            self.assertTrue(background_allowed(text,(),assisted=False))
            self.assertFalse(background_allowed(text,('uncertain',),assisted=False))
            self.assertFalse(background_allowed(text,(),assisted=True))
        for text in ['select ship','select ship ../other','select ship A; fire','select ship ---']:
            self.assertIsNone(parse(text))

    def test_select_and_reject(self):
        from unittest.mock import Mock
        from sc_copilot.ship_voice import selection_response
        from sc_copilot.hud_profiles import Profiles
        from sc_copilot.warning_presets import save
        settings=Mock()
        saved={}
        settings.setValue.side_effect=saved.__setitem__
        settings.value.side_effect=saved.get
        settings.allKeys.side_effect=saved.keys
        owner=Mock(hud_history=HudHistory(),manual_awareness=ManualAwareness())
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def say(text):
                return selection_response(owner,root,settings,parse(text))
            self.assertIn('No saved ships',say('list saved ships'))
            Profiles(root/'hud-profiles.sqlite3',100,100,'RSI Scout').save('Hull',(1,1,20,20),1)
            HudHistory(root/'hud-history.sqlite3','Drake Scout').record({'hull_pct':66})
            save(settings,'Zeus One',PRESETS['Exploration'])
            self.assertIn('RSI Scout',say('list saved ships'))
            self.assertIn('Exploration',say('select ship Zeus One'))
            self.assertEqual(owner.manual_awareness.limits,PRESETS['Exploration'])
            owner.manual_awareness.update('hull_pct',80,10)
            self.assertIn('Zeus One',say('which ship is selected?'))
            self.assertIn('already selected',say('select ship ZEUS ONE'))
            self.assertIn('Multiple',say('switch to ship Scout'))
            self.assertIn('No matching',say('select ship Unknown'))
            self.assertIn('No matching',say('select ship RSI Scout and fire'))
            self.assertEqual(owner.manual_awareness.values['hull_pct'],(80,10))
            owner.stop_screenshot_watch.assert_called_once()
            self.assertIn('Drake Scout',say('switch to ship Drake Scout'))
            self.assertEqual(owner.manual_awareness.limits,DEFAULT_LIMITS)
            self.assertFalse(owner.manual_awareness.values)
            self.assertEqual(owner.hud_history.rows()[0][2],'66%')
            self.assertEqual(owner.stop_screenshot_watch.call_count,2)
            self.assertIn('RSI Scout',say('select ship RSI Scout'))
            self.assertFalse(owner.hud_history.rows())
