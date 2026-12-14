import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.condition_planner import repair_plan
from sc_copilot.combat_compare import compare
from sc_copilot.gameplay import command


def system(name,condition=50,minimum=60,weight=1,requires=None,**overrides):
    return dict(name=name,condition=condition,minimum=minimum,weight=weight,
                requires=requires or [],wear_per_hour=0,hours=1,repair_to=100,
                repair_minutes=5,materials=2,**overrides)


class RepairCombatTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'kb.sqlite')

    def test_dependency_aware_priority(self):
        scenario={'minutes':5,'materials':2,'systems':[
            system('Power',weight=1),system('Shield',condition=90,weight=10,requires=['Power']),
            system('Other',weight=5)]}
        r=repair_plan(scenario)
        self.assertEqual(r['repairs'],['Power'])
        self.assertEqual(r['baseline_score'],0)
        self.assertEqual(r['final_score'],11)
        self.assertIn('Power',command(self.kb,'/repair-plan '+json.dumps(scenario)))

    def test_wear_and_no_feasible_repair(self):
        s=system('Cooler',condition=80,minimum=70)
        s.update(wear_per_hour=10,hours=2)
        r=repair_plan({'minutes':0,'materials':0,'systems':[s]})
        self.assertEqual(r['systems'][0]['estimated_condition'],60)
        self.assertFalse(r['systems'][0]['final_ready'])
        self.assertEqual(r['repairs'],[])

    def test_invalid_dependencies_and_numeric_values(self):
        for s in (system('Power',requires=['Future']),system('Power',condition=True),
                  system('Power',condition=float('nan'))):
            with self.assertRaises(ValueError):repair_plan({'minutes':10,'materials':10,'systems':[s]})

    def insert(self,version,uid='one',alpha=10):
        row={'name':'Test Gun','version':version,'uuid':uid,'type':'WeaponGun',
             'vehicle_weapon':{'rpm':60,'damage':{'alpha_total':alpha}}}
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('items_WeaponGun','Test Gun',json.dumps(row),'fixture',version))

    def scenario(self):
        return {'version':'v1','seconds':10,'weapons':[
            {'weapon':'Test Gun','label':'Finite','capacity':5,'refill':0,'delay':0,'hit':100,'damage_factor':1},
            {'weapon':'Test Gun','label':'Reduced','capacity':10,'refill':0,'delay':0,'hit':50,'damage_factor':0.5}]}

    def test_exact_patch_comparison(self):
        self.insert('v1');self.insert('v2',alpha=500)
        rows=compare(self.kb,self.scenario())
        self.assertEqual([r['adjusted'] for r in rows],[50,25])
        self.assertEqual(rows[0]['label'],'Finite')
        self.assertIn('Exact snapshot v1',command(self.kb,'/weapon-compare '+json.dumps(self.scenario())))

    def test_ambiguous_weapon_requires_uuid(self):
        self.insert('v1');self.insert('v1','two')
        s=self.scenario()
        with self.assertRaises(ValueError):compare(self.kb,s)
        for item in s['weapons']:item['weapon']='uuid:one'
        self.assertEqual(len(compare(self.kb,s)),2)
        s['weapons'][0]['capacity']=True
        with self.assertRaises(ValueError):compare(self.kb,s)
