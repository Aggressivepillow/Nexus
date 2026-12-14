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


    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_ccu_form_roundtrip_confirmation(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.planner_forms import PlannerForm
        from sc_copilot.ccu_chain import plan
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/ccu-chain'))
        with patch('sc_copilot.ccu_chain.plan',side_effect=AssertionError('no optimizer')):
            dialog=PlannerForm(verb='/ccu-chain',scenario=obj)
            self.assertEqual(dialog.draft(),obj)
            dialog.validate_draft()
            self.assertEqual(json.loads(dialog.result_draft),obj)
            dialog.tables['upgrades'].setItem(0,4,QTableWidgetItem('yes'))
            confirmed=dialog.draft()
            self.assertTrue(confirmed['upgrades'][0]['confirmed'])
            dialog.tables['upgrades'].setItem(0,3,QTableWidgetItem('invalid'))
            with self.assertRaises(ValueError):dialog.draft()
            dialog.close()
        self.assertIn('No confirmed',plan(obj))
        self.assertIn('Additional cash 50.00',plan(confirmed))

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_market_form_roundtrip_and_invalid_case(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.planner_forms import PlannerForm
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/cargo-risk'))
        with patch('sc_copilot.cargo_risk.review',side_effect=AssertionError('no optimizer')):
            dialog=PlannerForm(verb='/cargo-risk',scenario=obj)
            self.assertEqual(dialog.draft(),obj)
            dialog.validate_draft()
            self.assertEqual(json.loads(dialog.result_draft),obj)
            dialog.tables['quotes'].setItem(0,0,QTableWidgetItem('Unknown case'))
            with self.assertRaises(ValueError):dialog.draft()
            dialog.close()

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_timeline_form_roundtrip_and_named_override(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.planner_forms import PlannerForm
        from sc_copilot.engineering import timeline
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/engineering-timeline'))
        obj['stages'].append({'name':'Example failure','seconds':5,'power':None,'cooling':None,'conditions':{'Example shield':0}})
        with patch('sc_copilot.engineering.timeline',side_effect=AssertionError('no timeline')):
            dialog=PlannerForm(verb='/engineering-timeline',scenario=obj)
            self.assertEqual(dialog.draft(),obj)
            dialog.validate_draft()
            self.assertEqual(json.loads(dialog.result_draft),obj)
            dialog.tables['stages'].removeRow(1)
            with self.assertRaises(ValueError):dialog.draft()
            dialog.close()
        self.assertIn('Example failure | elapsed 15s | shield 70',timeline(obj))

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
    def test_practice_form_roundtrip_and_pair_validation(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QTableWidgetItem
        from sc_copilot.planner_forms import PlannerForm
        app=QApplication.instance() or QApplication([])
        obj=json.loads(example('/practice-compare'))
        obj['metrics'].append('power_margin')
        for pair in obj['pairs']:
            pair['baseline']['power_margin']=-2.5
            pair['variant']['power_margin']=1.5
        with patch('sc_copilot.practice_compare.review',side_effect=AssertionError('no statistics until execution')):
            dialog=PlannerForm(verb='/practice-compare',scenario=obj)
            self.assertEqual(dialog.draft(),obj)
            dialog.validate_draft()
            self.assertEqual(json.loads(dialog.result_draft),obj)
            table=dialog.tables['pairs']
            table.setItem(0,1,QTableWidgetItem('power_margin'))
            with self.assertRaises(ValueError):dialog.draft()
            table.setItem(0,1,QTableWidgetItem('fuel_used'))
            table.setItem(0,0,QTableWidgetItem('4'))
            with self.assertRaises(ValueError):dialog.draft()
            dialog.close()

    def test_timeline_validates_all_stages_before_simulation(self):
        from sc_copilot.engineering import timeline,simulate
        obj=json.loads(example('/engineering-timeline'))
        obj['stages'].append({'name':'Invalid','seconds':1,'power':None,'cooling':None,'conditions':{'Unknown':0}})
        with patch('sc_copilot.engineering.simulate',wraps=simulate) as call:
            with self.assertRaises(ValueError):timeline(obj)
            self.assertEqual(call.call_count,1)
