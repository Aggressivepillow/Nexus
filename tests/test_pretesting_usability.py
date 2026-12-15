import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.setup import voice_files,setup_steps,WHISPER_FILES
from sc_copilot.planner_catalog import ENTRIES
from sc_copilot.planner_input import prepare
from sc_copilot.scenario_templates import example
from sc_copilot.recent_forms import validate

class PretestingUsabilityTests(unittest.TestCase):
    def test_voice_folder_missing_empty_and_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            self.assertIn('model.bin',voice_files(folder))
            for f in WHISPER_FILES:(root/f).write_bytes(b'x')
            self.assertIn('nonempty local files present',voice_files(folder))
            (root/'model.bin').write_bytes(b'')
            self.assertIn('Missing or empty',voice_files(folder))
    def test_ordered_setup(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            result=dict(setup_steps(kb,'qwen2.5:3b','offline','',False))
            self.assertIn('Offline',result['AI mode'])
            self.assertIn('SHA-256',result['2. Knowledge and recovery'])
            self.assertIn('RX 6700 XT',result['4. Dual GPU (optional)'])
            self.assertIn('CI success is not physical acceptance',result['7. Personal acceptance'])
    def test_prepare_structured_commands(self):
        by_verb={e.verb:e for e in ENTRIES}
        entry=by_verb['/history-recommend']
        self.assertEqual(json.loads(prepare(entry,example(entry.verb)).split(' ',1)[1]),json.loads(example(entry.verb)))
        for invalid in ('','invalid','null','1','{"a":1,"a":2}'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):prepare(entry,invalid)
        self.assertEqual(prepare(by_verb['/crew-objectives'],'ignored'),'/crew-objectives')
    def test_recent_validation(self):
        obj=json.loads(example('/shield-stress'));obj['events'][1]['at']=0
        with self.assertRaises(ValueError):validate('/shield-stress',obj)
        obj=json.loads(example('/engineering-faults'));obj['systems'][0]['requires']=['Example shield']
        with self.assertRaises(ValueError):validate('/engineering-faults',obj)
        obj=json.loads(example('/history-recommend'));obj['min_attempts']=2
        with self.assertRaises(ValueError):validate('/history-recommend',obj)
    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_recent_graphical_roundtrips(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.planner_forms import PlannerForm
        app=QApplication.instance() or QApplication([])
        for verb in ('/shield-stress','/engineering-faults','/history-recommend'):
            with self.subTest(verb=verb):
                obj=json.loads(example(verb));dialog=PlannerForm(verb=verb,scenario=obj)
                self.assertEqual(dialog.draft(),obj)
                dialog.validate_draft()
                self.assertEqual(json.loads(dialog.result_draft),obj)
                dialog.close()
        dialog=PlannerForm(verb='/shield-stress',scenario=json.loads(example('/shield-stress')))
        dialog.tables['events'].setItem(1,0,QTableWidgetItem('0'))
        with self.assertRaises(ValueError):dialog.draft()
        dialog.close()
