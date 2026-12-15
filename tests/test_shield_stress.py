import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.shield_stress import compare,simulate

class ShieldStressTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.kb=Knowledge(Path(tmp.name)/'db.sqlite')
        self.obj={'patch':'v1','seconds':10,'initial_pct':100,'events':[{'at':0,'damage':80},{'at':5,'damage':50}],
                  'shields':[{'shield':'A','capacity_pct':100,'regen_pct':100}]}
        self.add('A','a')
    def add(self,name,uid,version='v1',**extra):
        row={'name':name,'uuid':uid,'version':version,'type':'Shield','shield':{'max_health':100,'regen_rate':10,'regen_delay':{'damage':2,'downed':4}},**extra}
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('items_Shield',name,json.dumps(row),'fixture',version))
    def test_damage_and_recovery(self):
        hp,minimum,depleted,overflow,points=simulate(100,10,2,4,100,[(0,80),(5,50)],10)
        self.assertEqual((hp,minimum,depleted,overflow),(10,0,1,0))
        self.assertEqual(points,[(0,20),(5,0)])
        self.assertIn('final 10.00/100.00',compare(self.kb,self.obj))
    def test_overflow_and_no_recharge(self):
        hp,minimum,depleted,overflow,_=simulate(100,0,2,4,100,[(0,120),(5,30)],10)
        self.assertEqual((hp,minimum,depleted,overflow),(0,0,1,50))
    def test_exact_patch_and_duplicate(self):
        self.add('A','old','v0')
        self.assertIn('A: final',compare(self.kb,self.obj))
        self.add('A','duplicate')
        with self.assertRaisesRegex(ValueError,'ambiguous'):compare(self.kb,self.obj)
        self.obj['shields'][0]['shield']='uuid:a'
        self.assertIn('A: final',compare(self.kb,self.obj))
    def test_unit_and_time_validation(self):
        self.add('B','b',field_units={'shield.max_health':'HP'})
        self.obj['shields'].append({'shield':'B','capacity_pct':100,'regen_pct':100})
        with self.assertRaisesRegex(ValueError,'mixed declared units'):compare(self.kb,self.obj)
        self.obj['shields'].pop()
        self.obj['events'].append({'at':5,'damage':1})
        with self.assertRaisesRegex(ValueError,'strictly increasing'):compare(self.kb,self.obj)
    def test_native_command(self):
        self.assertIn('Game shield stress comparison',command(self.kb,'/shield-stress '+json.dumps(self.obj)))
