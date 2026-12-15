import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.crew_workload import plan

def crew(n,rest=0,limit=60):
    return dict(name=n,skills={'pilot':80},equipment=['kit'],available=[[0,60]],max_minutes=limit,rest=rest)
def task(n,a,b,required=True):
    return dict(name=n,role='pilot',start=a,end=b,minimum=50,equipment=['kit'],required=required,priority=10)

class CrewWorkloadTests(unittest.TestCase):
    def test_balanced_handoff(self):
        r=plan(dict(minutes=60,crew=[crew('A'),crew('B')],tasks=[task('First',0,30),task('Second',30,60)]))
        self.assertIn('2/2 required tasks covered',r)
        self.assertIn('A: 30/60 minutes',r)
        self.assertIn('B: 30/60 minutes',r)
        self.assertIn('pilot at 30 min: A → B',r)
    def test_rest_overlap_and_required_priority(self):
        r=plan(dict(minutes=60,crew=[crew('A',rest=5)],tasks=[task('Optional',0,20,False),task('Required',20,40)]))
        self.assertIn('Optional (pilot): UNFILLED',r)
        self.assertIn('Required (pilot): A',r)
        r=plan(dict(minutes=60,crew=[crew('A')],tasks=[task('First',0,30),task('Second',20,40)]))
        self.assertIn('1/2 required tasks covered',r)
        self.assertIn('HOLD',r)
    def test_availability_gear_and_cap(self):
        p=crew('A',limit=20);p['available']=[[10,40]]
        r=plan(dict(minutes=60,crew=[p],tasks=[task('Early',0,10),task('Long',10,35),task('Fit',20,40)]))
        self.assertIn('1/3 required tasks covered',r)
        self.assertIn('Fit (pilot): A',r)
        p['equipment']=[]
        self.assertIn('0/1 required tasks covered',plan(dict(minutes=60,crew=[p],tasks=[task('Fit',20,40)])))
    def test_validation_and_search_limit(self):
        obj=dict(minutes=60,crew=[crew('A')],tasks=[task('First',0,30)])
        with patch('sc_copilot.crew_workload.MAX_STATES',1):
            with self.assertRaisesRegex(ValueError,'search limit'):plan(obj)
        obj['crew'][0]['available']=[[0,40],[30,60]]
        with self.assertRaises(ValueError):plan(obj)
    def test_command(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            self.assertIn('Manual crew workload schedule',command(kb,'/crew-workload '+json.dumps(dict(minutes=60,crew=[crew('A')],tasks=[task('First',0,30)]))))
