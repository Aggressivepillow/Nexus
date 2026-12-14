import importlib.util
import json
import os
import unittest
from unittest.mock import patch
from sc_copilot.scenario_templates import example
from sc_copilot.condition_planner import repair_plan,validate
from sc_copilot.mission_economy import cargo,validate_cargo


class PlannerFormTests(unittest.TestCase):
    def test_shared_validators_and_solver_results(self):
        obj=json.loads(example('/cargo-basket'))
        self.assertEqual(validate_cargo(obj)[:3],(2,20,0))
        self.assertIn('net 10 aUEC',cargo(obj))
        obj=json.loads(example('/repair-material-plan'))
        self.assertEqual(validate(obj['scenario'],stock=obj['stock'],demands=obj['demands'])[:2],(5,2))
        self.assertEqual(repair_plan(obj['scenario'],stock=obj['stock'],demands=obj['demands'])['repairs'],['Example power'])

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_cargo_form_roundtrip_and_large_budget(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.planner_forms import PlannerForm
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/cargo-basket'));obj['budget']=10**12
        with patch('sc_copilot.mission_economy.cargo',side_effect=AssertionError('no optimizer')):
            dialog=PlannerForm(verb='/cargo-basket',scenario=obj)
            self.assertEqual(dialog.draft(),obj)
            dialog.validate_draft()
            self.assertEqual(json.loads(dialog.result_draft),obj)
            dialog.tables['items'].setItem(0,1,QTableWidgetItem('1.5'))
            with self.assertRaises(ValueError):dialog.draft()
            dialog.close()

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_repair_form_roundtrip_and_dependency_order(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.planner_forms import PlannerForm
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/repair-plan'))
        obj['systems'].append({**obj['systems'][0],'name':'Example cooling','condition':60.5,'requires':['Example power']})
        with patch('sc_copilot.condition_planner.repair_plan',side_effect=AssertionError('no optimizer')):
            dialog=PlannerForm(verb='/repair-plan',scenario=obj)
            self.assertEqual(dialog.draft(),obj)
            dialog.validate_draft()
            self.assertEqual(json.loads(dialog.result_draft),obj)
            dialog.tables['systems'].setItem(0,9,QTableWidgetItem('Example cooling'))
            with self.assertRaises(ValueError):dialog.draft()
            dialog.close()

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_material_form_roundtrip_and_unknown_material(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.planner_forms import PlannerForm
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/repair-material-plan'))
        obj['stock']['Other']=0.5
        dialog=PlannerForm(verb='/repair-material-plan',scenario=obj)
        self.assertEqual(dialog.draft(),obj)
        dialog.validate_draft()
        self.assertEqual(json.loads(dialog.result_draft),obj)
        dialog.tables['demands'].setItem(0,1,QTableWidgetItem('Unknown'))
        with self.assertRaises(ValueError):dialog.draft()
        dialog.close()
