import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command

class Planning(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();p=Path(self.t.name);self.k=Knowledge(p/'db');f=p/'kb.json'
        ship={'name':'A','version':'v','weaponry':{'pilot_sustained_dps':10},'ports':[{'name':'p','editable':True,'sizes':{'min':1,'max':1},'compatible_types':[{'type':'WeaponGun','sub_types':['Gun']}]}]}
        def gun(name,size,sub,version,tags):return {'name':name,'type':'WeaponGun','size':size,'sub_type':sub,'version':version,'required_tags':tags,'vehicle_weapon':{'damage':{'burst':30}}}
        f.write_text(json.dumps({'ships':[ship,{'name':'B','version':'v','shield_hp':100}], 'items_WeaponGun':[gun('good',1,'Gun','v',[]),gun('badsize',2,'Gun','v',[]),gun('badtag',1,'Gun','v',['other']),gun('badsub',1,'Other','v',[]),gun('badpatch',1,'Gun','w',[])], 'missions':[{'title':'Salvage Valid','released':True,'illegal':False,'reward_min':100,'reward_currency':'UEC','time_to_complete_minutes':10},{'title':'Salvage Invalid','released':True,'illegal':False,'reward_min':100,'reward_currency':'UEC','time_to_complete_minutes':0}]}));self.k.ingest(f)
    def tearDown(self):self.t.cleanup()
    def test_fit(self):
        r=command(self.k,'/fit A | combat');self.assertIn('good: 30',r);self.assertNotIn('badsize',r);self.assertNotIn('badtag',r);self.assertNotIn('badsub',r);self.assertNotIn('badpatch',r)
    def test_combat(self):self.assertIn('10.00 seconds',command(self.k,'/combat A | B'));self.assertIn('NOT actual',command(self.k,'/combat A | B'))
    def test_efficiency(self):
        r=command(self.k,'/efficiency salvage');self.assertIn('600 UEC/h',r);self.assertNotIn('Invalid',r)
