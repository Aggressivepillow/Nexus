import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.intelligence import preferences
from sc_copilot.voice_review import reply_for_speech
from sc_copilot.model_policy import validate_configuration
from sc_copilot.scenario_templates import example
from sc_copilot.recent_forms import validate

class VerbosityDecisionSettingsTests(unittest.TestCase):
    def test_verbosity_preferences_independent(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            preferences(kb,'verbosity','high')
            preferences(kb,'speech_verbosity','low')
            p=preferences(kb)
            self.assertEqual((p['verbosity'],p['speech_verbosity']),('high','low'))
            with self.assertRaises(ValueError):preferences(kb,'speech_verbosity','invalid')
    def test_spoken_reply_lengths(self):
        text='Complete sentence with context. '*100
        for level,limit in [('low',400),('medium',1200),('high',2000)]:
            with self.subTest(level=level):
                result=reply_for_speech(text,level)
                self.assertLessEqual(len(result),limit)
                self.assertIn('Full response',result)
                self.assertEqual(reply_for_speech('Short.',level),'Short.')
        self.assertGreater(len(reply_for_speech(text,'high')),len(reply_for_speech(text,'low')))
    def test_gpu_configuration(self):
        self.assertTrue(validate_configuration('',False,12,2))
        self.assertTrue(validate_configuration('luid_0x00000000_0x00001234',True,12,2))
        for draft in [('',True,12,2),('bad',False,12,2),('',False,12,12),('',False,12,13)]:
            with self.subTest(draft=draft),self.assertRaises(ValueError):validate_configuration(*draft)
    def test_decision_validation(self):
        obj=json.loads(example('/operation-decision'))
        self.assertEqual(validate('/operation-decision',obj),obj)
        obj['checks']['unknown_key']='confirmed'
        with self.assertRaises(ValueError):validate('/operation-decision',obj)
    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_decision_form_roundtrip(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot.planner_forms import PlannerForm
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/operation-decision'))
        dialog=PlannerForm(verb='/operation-decision',scenario=obj)
        self.assertEqual(dialog.draft(),obj)
        dialog.validate_draft()
        self.assertEqual(json.loads(dialog.result_draft),obj)
        dialog.fields['fuel_remaining'].setText('invalid')
        with self.assertRaises(ValueError):dialog.draft()
        dialog.close()
