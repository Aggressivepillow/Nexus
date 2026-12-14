import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.expedition import plan
from sc_copilot.gameplay import command


def scenario():
    return {'start':'A','destinations':['A','C','D'],'minutes':30,'capacity':10,'fuel':8,'reserve':2,
            'legs':[['A','B',4,4],['B','C',4,6],['C','A',4,2]],
            'refuel':{'B':3},
            'tasks':[{'name':'Survey','location':'B','minutes':2,'fuel':1,'deadline':10,'net':100,'requires':[],'confirmed':True},
                     {'name':'Delivery','location':'C','minutes':2,'fuel':1,'deadline':20,'net':200,'requires':['Survey'],'confirmed':True}]}


class ExpeditionTests(unittest.TestCase):
    def test_refuel_and_multiple_destinations(self):
        r=plan(scenario())
        a,c,d=r['destinations']
        self.assertTrue(a['feasible'])
        self.assertEqual(c['net'],300)
        self.assertEqual(c['tasks'],['Survey','Delivery'])
        self.assertTrue(any('Refuel' in s['action'] for s in c['steps']))
        self.assertTrue(all(s['fuel']>=2 for s in c['steps']))
        self.assertFalse(d['feasible'])

    def test_deadline_and_unconfirmed_dependency(self):
        s=scenario();s['tasks'][0]['deadline']=5
        self.assertEqual(plan(s)['destinations'][1]['net'],0)
        s=scenario();s['tasks'][0]['confirmed']=False
        r=plan(s);self.assertEqual(r['excluded_unconfirmed'],['Survey'])
        self.assertEqual(r['destinations'][1]['tasks'],[])

    def test_explain_transitive_prerequisite_blocks(self):
        s=scenario()
        s['tasks'][0]['confirmed']=False
        s['tasks'].append({'name':'Return report','location':'C','minutes':1,'fuel':0,'deadline':25,'net':100,'requires':['Delivery'],'confirmed':True})
        r=plan(s)
        self.assertEqual(r['excluded_unconfirmed'],['Survey'])
        self.assertEqual(r['blocked_prerequisites'],['Delivery','Return report'])
        self.assertEqual(r['destinations'][1]['tasks'],[])
        self.assertEqual(r['destinations'][1]['not_feasible'],[])

    def test_explain_feasible_but_unselected_tasks(self):
        s=scenario()
        s['tasks']=[{'name':'Loss','location':'B','minutes':1,'fuel':0,'deadline':20,'net':-100,'requires':[],'confirmed':True},
                    {'name':'Late','location':'C','minutes':2,'fuel':0,'deadline':1,'net':500,'requires':[],'confirmed':True}]
        r=plan(s)['destinations'][1]
        self.assertTrue(r['feasible'])
        self.assertEqual(r['tasks'],[])
        self.assertEqual(r['feasible_not_selected'],['Loss'])
        self.assertEqual(r['not_feasible'],['Late'])

    def test_reserve_and_no_refuel(self):
        s=scenario();s['refuel']={}
        self.assertFalse(plan(s)['destinations'][1]['feasible'])
        s['reserve']=9
        with self.assertRaises(ValueError):plan(s)

    def test_cycles_and_ambiguous_names_rejected(self):
        s=scenario();s['tasks'][0]['requires']=['Delivery']
        with self.assertRaises(ValueError):plan(s)
        s=scenario();s['legs'].append(['a','C',1,1])
        with self.assertRaises(ValueError):plan(s)

    def test_command_and_negative_net_choice(self):
        s=scenario();s['tasks'][0]['net']=-500
        self.assertEqual(plan(s)['destinations'][1]['net'],0)
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            result=command(kb,'/expedition-plan '+json.dumps(s))
            self.assertIn('independent optimized routes',result)
            self.assertIn('D: no feasible route',result)
