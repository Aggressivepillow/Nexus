import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.player_tools import import_hangar
from sc_copilot.ccu_chain import plan
from sc_copilot.condition_planner import repair_plan
from sc_copilot.gameplay import command


def upgrade(a,b,cost,kind='credit-eligible',confirmed=True):
    return {'from':a,'to':b,'price':cost,'kind':kind,'confirmed':confirmed}


def chain():
    return {'currency':'USD','start':'A','target':'C','credit':20,
            'ships':[{'name':'A','value':50},{'name':'B','value':100},{'name':'C','value':150}],
            'upgrades':[upgrade('A','C',25,'cash-only'),upgrade('A','B',0,'owned'),upgrade('B','C',30)]}


def system(name,weight):
    return {'name':name,'condition':20,'minimum':60,'wear_per_hour':0,'hours':0,'repair_to':100,
            'repair_minutes':2,'materials':1,'weight':weight,'requires':[]}


class OwnedPlanningTests(unittest.TestCase):
    def test_quantity_import_idempotent_and_non_destructive(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);kb=Knowledge(root/'kb.sqlite');p=root/'hangar.json'
            obj={'format':'sc-copilot-hangar-v2','ships':[{'name':'Example','quantity':3}]}
            p.write_text(json.dumps(obj))
            self.assertIn('3 additional',import_hangar(kb,p))
            self.assertIn('0 additional',import_hangar(kb,p))
            obj['ships'][0]['quantity']=1;p.write_text(json.dumps(obj))
            self.assertIn('0 additional',import_hangar(kb,p))
            with kb.connect() as db:self.assertEqual(db.execute('SELECT count(*) FROM hangar').fetchone()[0],3)
            obj['ships'][0]['quantity']=True;p.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):import_hangar(kb,p)

    def test_legacy_import_and_duplicate_v2(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);kb=Knowledge(root/'kb.sqlite');p=root/'hangar.json'
            p.write_text('{"ships":["Example","example"]}')
            self.assertIn('1 distinct',import_hangar(kb,p))
            p.write_text('{"format":"sc-copilot-hangar-v2","ships":[{"name":"Example","quantity":2},{"name":"example","quantity":1}]}')
            with self.assertRaises(ValueError):import_hangar(kb,p)

    def test_ccu_credit_eligible_vs_cash_only(self):
        obj=chain()
        self.assertIn('Additional cash 10.00 USD; credit used 20.00',plan(obj))
        obj['upgrades'][2]['confirmed']=False
        self.assertIn('Additional cash 25.00 USD; credit used 0.00',plan(obj))
        obj['upgrades'][0]['confirmed']=False
        self.assertIn('No confirmed',plan(obj))

    def test_ccu_rejects_nonincreasing_values_and_bad_prices(self):
        obj=chain();obj['upgrades'].append(upgrade('C','A',0,'owned'))
        with self.assertRaises(ValueError):plan(obj)
        obj=chain();obj['upgrades'][0]['price']=0.001
        with self.assertRaises(ValueError):plan(obj)

    def test_separate_repair_material_constraints(self):
        obj={'minutes':10,'materials':10,'systems':[system('Power',10),system('Cooling',5)]}
        stock={'RMC':1,'Other':2};demands={'Power':{'RMC':1},'Cooling':{'RMC':1,'Other':1}}
        self.assertEqual(repair_plan(obj)['repairs'],['Power','Cooling'])
        self.assertEqual(repair_plan(obj,stock=stock,demands=demands)['repairs'],['Power'])
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            result=command(kb,'/repair-material-plan '+json.dumps({'scenario':obj,'stock':stock,'demands':demands}))
            self.assertIn('RMC: 1 used / 1 declared',result)
        demands['Power']['Unknown']=1
        with self.assertRaises(ValueError):repair_plan(obj,stock=stock,demands=demands)
