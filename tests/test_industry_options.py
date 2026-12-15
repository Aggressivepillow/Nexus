import json
import tempfile
import unittest
from pathlib import Path
from copy import deepcopy
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.industry_options import compare

class IndustryOptionsTests(unittest.TestCase):
    def setUp(self):
        self.obj=dict(activity='mining',patch='v1',crew=2,budget=1000,raw_capacity=20,output_capacity=20,
                      materials=[dict(name='A',raw_scu=10),dict(name='B',raw_scu=10)],options=[
            dict(name='Direct',confirmed=True,costs=100,work=20,travel=5,handling=5,processing=0,
                 outputs={'A':dict(yield_pct=50,price=100,demand_scu=10),'B':dict(yield_pct=50,price=100,demand_scu=10)}),
            dict(name='Refined',confirmed=True,costs=200,work=20,travel=5,handling=5,processing=60,
                 outputs={'A':dict(yield_pct=100,price=100,demand_scu=10),'B':dict(yield_pct=100,price=100,demand_scu=10)})])
    def test_elapsed_vs_total_and_crew(self):
        r=compare(self.obj)
        self.assertIn('Highest modeled elapsed-hour earnings: Direct. Highest total net: Refined.',r)
        self.assertIn('net 900.00; 450.00 per crew member',r)
        self.assertIn('1,800.00 aUEC/elapsed hour',r)
        self.assertIn('90 elapsed min; 30 active min; 1,200.00 aUEC/elapsed hour',r)
    def test_unsold_not_counted(self):
        self.obj['options'][0]['outputs']['A']['demand_scu']=2
        r=compare(self.obj)
        self.assertIn('sold 7.00; unsold 3.00; recovery loss 10.00',r)
        self.assertIn('net 600.00; 300.00 per crew member',r)
    def test_capacity_budget_availability(self):
        self.obj['output_capacity']=10
        self.assertIn('Excluded: Refined: output storage exceeded',compare(self.obj))
        self.obj['options'][0]['confirmed']=False
        self.assertIn('No feasible confirmed option',compare(self.obj))
        self.obj['options'][0]['confirmed']=True
        self.obj['budget']=50
        self.assertIn('upfront budget exceeded',compare(self.obj))
    def test_invalid_schema(self):
        for bad in (True,-1,float('nan'),101):
            o=deepcopy(self.obj);o['options'][0]['outputs']['A']['yield_pct']=bad
            with self.assertRaises(ValueError):compare(o)
        self.obj['options'][0]['outputs'].pop('B')
        with self.assertRaises(ValueError):compare(self.obj)
    def test_native_command(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            self.assertIn('Mining processing alternatives',command(kb,'/industry-options '+json.dumps(self.obj)))
