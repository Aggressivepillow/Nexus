import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.intelligence import preferences
from sc_copilot.operational_context import preflight
from sc_copilot.scenario_templates import example


class CrewEditorTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_roundtrip(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot.crew_qt import CrewEditor
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/crew-assignment'))
        obj['crew'][0]['equipment']=['Example gear']
        obj['crew'][0]['skills']['engineering']=55
        obj['roles'][0]['equipment']=['Example gear']
        obj['absent']=[obj['crew'][0]['name']]
        dialog=CrewEditor(scenario=obj)
        self.assertEqual(dialog.draft(),obj)
        dialog.validate_draft()
        self.assertEqual(json.loads(dialog.result_draft),obj)
        dialog.close()
        obj['crew'][0]['equipment']=['Example; gear']
        with self.assertRaises(ValueError):CrewEditor(scenario=obj)

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_invalid_skill_reference(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.crew_qt import CrewEditor
        app=QApplication.instance() or QApplication([])
        dialog=CrewEditor(scenario=json.loads(example('/crew-assignment')))
        dialog.tables['skills'].setItem(0,0,QTableWidgetItem('Missing player'))
        with self.assertRaises(ValueError):dialog.draft()
        dialog.close()

    def test_preflight_holds_ambiguous_or_missing_ship(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            preferences(kb,'ship','Example ship')
            with patch('sc_copilot.gameplay.command',side_effect=AssertionError('no stock advisor')):
                self.assertIn('absent or ambiguous',preflight(kb))
                with kb.connect() as db:
                    for v in ('v1','v2'):
                        db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Example ship',json.dumps({'name':'Example ship','version':v}),'fixture',v))
                self.assertIn('absent or ambiguous',preflight(kb))

    def test_preflight_chains_only_declared_role(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            preferences(kb,'ship','Example ship')
            preferences(kb,'role','engineer')
            with kb.connect() as db:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Example ship',json.dumps({'name':'Example ship','version':'v1'}),'fixture','v1'))
            with patch('sc_copilot.gameplay.command',return_value='fixture result') as advisor:
                self.assertIn('Example ship [v1]',preflight(kb))
                self.assertEqual([call.args[1] for call in advisor.call_args_list],['/maintenance Example ship','/resources Example ship','/ship-signatures Example ship','/ship-readiness Example ship | engineering'])
