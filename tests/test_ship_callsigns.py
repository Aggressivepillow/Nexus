import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from sc_copilot import ship_callsigns as calls
from sc_copilot.ship_voice import parse, selection_response, respond
from sc_copilot.hud_history import HudHistory
from sc_copilot.manual_awareness import ManualAwareness
from sc_copilot.game_input_policy import background_allowed


class CallsignTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data=Path(folder.name)
        self.path=self.data/'hud-history.sqlite3'
        self.owner=Mock(hud_history=HudHistory(),manual_awareness=ManualAwareness());self.owner.crew.denied.return_value=None
        self.settings=Mock()
        self.settings.allKeys.return_value=[]
        self.settings.value.return_value=None
        calls.replace(self.data,'RSI Zeus','Raven\nBlue  Sky',['RSI Zeus'])

    def say(self,text):
        return selection_response(self.owner,self.data,self.settings,parse(text))

    def status(self):
        return respond(parse('report ship status for Raven'),self.owner.manual_awareness,
                       self.owner.hud_history.ship,self.settings,self.path,20)

    def test_saved_selection_and_status(self):
        self.assertIn('Raven for RSI Zeus', self.say('list call signs'))
        HudHistory(self.path,'RSI Zeus').record({'shield_pct':77})
        self.assertIn('77%',self.status())
        self.assertFalse(self.owner.hud_history.ship)
        self.assertIn('Selected RSI Zeus',self.say('Select ship blue sky.'))
        self.owner.manual_awareness.update('shield_pct',45,15)
        self.assertIn('45%',self.status())
        self.assertIn('already selected',self.say('switch to ship RAVEN'))
        self.owner.stop_screenshot_watch.assert_called_once()
        self.assertFalse(background_allowed('select ship Raven',('uncertain',),assisted=False))

    def test_conflicts_and_atomic_edits(self):
        calls.replace(self.data,'Titan','Gold',[])
        for text in [' Raven ','RSI Zeus','zeus','A\na','a/b','---','x'*49]:
            with self.assertRaises(ValueError):
                calls.replace(self.data,'Titan',text,['RSI Zeus'])
            self.assertEqual(calls.read(self.data)['gold'],('Gold','Titan'))
        calls.replace(self.data,'rsi zeus','Eagle',[])
        self.assertNotIn('raven',calls.read(self.data))
        calls.replace(self.data,'RSI Zeus','',[])
        self.assertEqual(calls.read(self.data),{'gold':('Gold','Titan')})

    def test_new_ship_collision(self):
        HudHistory(self.path,'Drake Raven').record({'hull_pct':70})
        self.assertIn('Multiple ships match',self.say('select ship Raven'))
        self.assertIn('Multiple ships match',self.status())
        self.owner.stop_screenshot_watch.assert_not_called()
        self.assertIn('Selected Drake Raven',self.say('select ship Drake Raven'))

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_editor_and_dispatch(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        self.owner.hud_history=HudHistory(self.path,'RSI Zeus')
        with patch.object(desktop,'DATA',self.data),patch.object(desktop.QInputDialog,'getMultiLineText',
                side_effect=[('Falcon',False),('Falcon',True),('',True)]):
            desktop.Window.edit_ship_callsigns(self.owner)
            self.assertIn('raven',calls.read(self.data))
            desktop.Window.edit_ship_callsigns(self.owner)
            self.assertIn('Falcon for RSI Zeus',desktop.Window.hud_command(self.owner,'List callsigns'))
            desktop.Window.edit_ship_callsigns(self.owner)
            self.assertFalse(calls.read(self.data))
