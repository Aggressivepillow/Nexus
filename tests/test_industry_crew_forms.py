import importlib.util
import json
import os
import unittest
from unittest.mock import patch
from sc_copilot.scenario_templates import example
from sc_copilot.industry_options import compare
from sc_copilot.crew_workload import plan

class IndustryCrewFormTests(unittest.TestCase):
    def test_validation_only(self):
        obj=json.loads(example('/crew-workload'))
        with patch('sc_copilot.crew_workload.MAX_STATES',0):
            self.assertEqual(plan(obj,validate_only=True),obj)
            with self.assertRaisesRegex(ValueError,'search limit'):plan(obj)
        industry=json.loads(example('/industry-options'))
        self.assertEqual(compare(industry,validate_only=True),industry)
        industry['options'][0]['outputs']={}
        with self.assertRaises(ValueError):compare(industry,validate_only=True)
    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_industry_roundtrip_and_output_identity(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.planner_forms import PlannerForm
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/industry-options'))
        obj['materials'].append({'name':'Another material','raw_scu':2.5})
        obj['options'][0]['outputs']['Another material']={'yield_pct':90,'price':12,'demand_scu':2}
        dialog=PlannerForm(verb='/industry-options',scenario=obj)
        self.assertEqual(dialog.draft(),obj)
        dialog.validate_draft()
        self.assertEqual(json.loads(dialog.result_draft),obj)
        dialog.tables['outputs'].setItem(0,0,QTableWidgetItem('Unknown method'))
        with self.assertRaises(ValueError):dialog.draft()
        dialog.close()
    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_workload_roundtrip_and_availability(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.planner_forms import PlannerForm
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/crew-workload'))
        obj['crew'][0]['available']=[[0,30],[40,60]]
        with patch('sc_copilot.crew_workload.MAX_STATES',0):
            dialog=PlannerForm(verb='/crew-workload',scenario=obj)
            self.assertEqual(dialog.draft(),obj)
            dialog.validate_draft()
            self.assertEqual(json.loads(dialog.result_draft),obj)
            dialog.tables['availability'].setItem(1,1,QTableWidgetItem('20'))
            with self.assertRaises(ValueError):dialog.draft()
            dialog.close()
