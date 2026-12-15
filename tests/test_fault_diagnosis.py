import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.fault_diagnosis import diagnose

def system(name,condition,observed,requires=(),weight=1):
    return dict(name=name,condition=condition,minimum=50,observed=observed,requires=list(requires),weight=weight)

class FaultDiagnosisTests(unittest.TestCase):
    def review(self,*systems):
        return diagnose({'patch':'v1','systems':list(systems)})
    def test_upstream_fault_explains_dependents(self):
        r=self.review(system('Power',None,'unknown'),system('Cooling',100,'offline',['Power']),system('Shield',100,'offline',['Power','Cooling']))
        self.assertIn('1 minimal consistent hypotheses with 1 additional',r)
        self.assertIn('Inspect uncertain candidates: Power',r)
    def test_ambiguous_fault_candidates(self):
        r=self.review(system('Power',None,'unknown'),system('Cooling',None,'unknown'),system('Shield',100,'offline',['Power','Cooling']))
        self.assertIn('2 minimal consistent hypotheses with 1 additional',r)
        self.assertIn('Inspect uncertain candidates: Power, Cooling',r)
    def test_two_independent_faults(self):
        r=self.review(system('A',None,'offline'),system('B',None,'offline'))
        self.assertIn('1 minimal consistent hypotheses with 2 additional',r)
    def test_contradiction_and_restoration(self):
        r=self.review(system('Power',10,'offline',weight=2),system('Shield',100,'online',['Power'],weight=3))
        self.assertIn('No consistent hypothesis',r)
        self.assertIn('Power: weighted gain 5; modeled restored: Power, Shield',r)
    def test_validation_and_command(self):
        with self.assertRaises(ValueError):self.review(system('A',True,'offline'))
        with self.assertRaises(ValueError):self.review(system('A',None,'unknown',['B']))
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            self.assertIn('In-game engineering fault review',command(kb,'/engineering-faults '+json.dumps({'patch':'v1','systems':[system('A',100,'online')]})))
