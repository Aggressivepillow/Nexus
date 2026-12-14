import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.expedition_risk import review as expedition
from sc_copilot.practice_compare import review as practice
from sc_copilot.cargo_risk import review as cargo

def voyage():
    return {'scenario':{'start':'A','destinations':['B'],'minutes':20,'capacity':10,'fuel':8,'reserve':2,
                        'legs':[['A','B',5,4]],'refuel':{},'tasks':[]},
            'alternatives':[{'name':'Closed','closed_legs':[['A','B']],'closed_refuel':[],'fuel_percent':100,'task_net':{}},
                            {'name':'High consumption','closed_legs':[],'closed_refuel':[],'fuel_percent':200,'task_net':{}}]}

def trials():
    return {'version':'v1','ship':'Fixture','test':'Practice','baseline':'Stock','variant':'Candidate',
            'metrics':['hit_percent','fuel_used'],
            'pairs':[{'baseline':{'hit_percent':40,'fuel_used':5},'variant':{'hit_percent':50,'fuel_used':4}},
                     {'baseline':{'hit_percent':50,'fuel_used':5},'variant':{'hit_percent':55,'fuel_used':6}},
                     {'baseline':{'hit_percent':60,'fuel_used':6},'variant':{'hit_percent':65,'fuel_used':4}}]}

def market():
    def item(n,s):return {'name':n,'buy':10,'sell':s,'stock':2,'demand':2}
    return {'capacity':2,'budget':20,'scenarios':[{'name':'Normal','fees':0,'items':[item('A',30),item('B',16)]},
             {'name':'Adverse','fees':0,'items':[item('A',5),item('B',16)]}]}

class ScenarioRiskTests(unittest.TestCase):
    def test_expedition_closure_and_increased_fuel(self):
        obj=voyage();original=json.dumps(obj)
        result=expedition(obj)
        self.assertIn('B: 1/3 cases feasible',result)
        self.assertEqual(json.dumps(obj),original)

    def test_unknown_contingency_reference(self):
        obj=voyage();obj['alternatives'][0]['closed_legs']=[['B','A']]
        with self.assertRaises(ValueError):expedition(obj)

    def test_expedition_cancelled_prerequisites_and_delay(self):
        obj=voyage()
        obj['scenario']['tasks']=[
            {'name':'Survey','location':'A','minutes':1,'fuel':0,'deadline':3,'net':100,'requires':[],'confirmed':True},
            {'name':'Delivery','location':'B','minutes':1,'fuel':0,'deadline':8,'net':200,'requires':['Survey'],'confirmed':True}]
        obj['alternatives']=[
            {'name':'Cancelled','closed_legs':[],'closed_refuel':[],'fuel_percent':100,'task_net':{},'cancelled_tasks':['Survey']},
            {'name':'Delayed','closed_legs':[],'closed_refuel':[],'fuel_percent':100,'task_net':{},'travel_time_percent':200}]
        original=json.dumps(obj)
        report=expedition(obj)
        for phrase in ('Blocked by unconfirmed prerequisite chain: Delivery','Excluded unconfirmed or cancelled: Survey','Dropped objectives: Survey, Delivery','Dropped objectives: Delivery','Change vs baseline: net -300 aUEC','Change vs baseline: net -200 aUEC','B: 3/3 cases feasible'):
            self.assertIn(phrase,report)
        self.assertEqual(original,json.dumps(obj))
        obj['alternatives'][0]['cancelled_tasks']=['Unknown']
        with self.assertRaises(ValueError):expedition(obj)
        obj['alternatives'][0]['cancelled_tasks']=[]
        obj['alternatives'][1]['travel_time_percent']=301
        with self.assertRaises(ValueError):expedition(obj)

    def test_paired_practice_metrics(self):
        result=practice(trials())
        self.assertIn('paired change median +5',result)
        self.assertIn('2 favored, 1 unfavored',result)
        obj=trials();obj['pairs'][0]['variant']['hit_percent']=101
        with self.assertRaises(ValueError):practice(obj)

    def test_market_common_basket(self):
        result=cargo(market())
        self.assertIn('2 SCU B',result)
        self.assertIn('Lowest modeled net 12 aUEC',result)

    def test_market_sensitivity_and_capital_exposure(self):
        obj=market()
        obj['scenarios'][0]['items'][1]['sell']=20
        result=cargo(obj)
        for text in ('2 SCU B','Lowest modeled net 12 aUEC','Highest modeled net 20 aUEC','net spread 8','peak capital committed 20','minimum remaining budget 0','Worst-net cases: Adverse','Minimum modeled break-even sales markdown 37.50%','return on committed capital 60.00%'):
            self.assertIn(text,result)
        obj['budget']=0
        result=cargo(obj)
        self.assertIn('no purchase',result)
        self.assertIn('Break-even sales markdown not applicable without a purchase',result)
        self.assertIn('return on committed capital not applicable',result)

    def test_market_shared_stock_and_budget(self):
        obj=market();obj['scenarios'][1]['items'][1]['stock']=1
        self.assertIn('1 SCU B',cargo(obj))
        obj['budget']=0;self.assertIn('no purchase',cargo(obj))
        obj['scenarios'][1]['items'].pop()
        with self.assertRaises(ValueError):cargo(obj)

    def test_dispatch(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            for verb,obj,expected in [('/expedition-contingencies',voyage(),'1/3 cases feasible'),
                                      ('/practice-compare',trials(),'paired practice review'),
                                      ('/cargo-risk',market(),'Lowest modeled net 12')]:
                self.assertIn(expected,command(kb,verb+' '+json.dumps(obj)))
