import importlib.util
import json
import os
import unittest
from sc_copilot.scenario_templates import example
from sc_copilot.scenario_draft import draft
from sc_copilot.expedition import validate


class DraftTests(unittest.TestCase):
    def provider(self,result):
        class Fake:
            def chat(self,messages):
                return result
        return Fake()

    def test_complete_draft_never_confirms_tasks(self):
        obj=json.loads(example('/expedition-plan'))
        obj['tasks']=[{'name':'Survey','location':'Example B','minutes':2,'fuel':1,'deadline':20,'net':100,'requires':[],'confirmed':True}]
        result=draft(self.provider(json.dumps({'scenario':obj,'missing':[]})),'Example inputs')
        self.assertFalse(result['scenario']['tasks'][0]['confirmed'])
        self.assertEqual(result['scenario']['legs'],obj['legs'])

    def test_missing_details(self):
        result=draft(self.provider('{"scenario":null,"missing":["Fuel capacity"]}'),'Incomplete inputs')
        self.assertIsNone(result['scenario'])
        self.assertEqual(result['missing'],['Fuel capacity'])

    def test_invalid_response_rejected(self):
        for raw in ('not JSON','{"scenario":{},"missing":[]}','{"scenario":{},"missing":["fuel"]}',
                    '{"scenario":null,"missing":[]}', '{"scenario":null,"missing":["fuel"],"command":"/run"}',
                    '{"scenario":null,"missing":[],"missing":["fuel"]}'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):draft(self.provider(raw),'inputs')

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_graphical_editor_roundtrip(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot.expedition_qt import ExpeditionEditor
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/expedition-plan'))
        obj['refuel']={'Example B':3}
        obj['tasks']=[{'name':'Survey','location':'Example B','minutes':2,'fuel':1,'deadline':20,'net':100,'requires':[],'confirmed':False}]
        dialog=ExpeditionEditor(scenario=obj)
        self.assertEqual(dialog.draft(),obj)
        dialog.validate_draft()
        self.assertEqual(json.loads(dialog.result_draft),obj)
        dialog.close()
        obj['destinations']=['Example; B']
        with self.assertRaises(ValueError):ExpeditionEditor(scenario=obj)
