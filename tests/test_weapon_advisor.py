import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.weapon_advisor import assembly_check,assembly_ports,weapon_cycle,missile_plan,firing_model
from sc_copilot.gameplay import command

class WeaponAdvisorTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.kb=Knowledge(self.root/'test.sqlite')
        def port(name,kind,size,sub,**kw):return dict(name=name,type=kind,editable=True,sizes={'min':size,'max':size},compatible_types=[{'type':kind,'sub_types':[sub]}],required_tags=[],port_tags=[],**kw)
        def item(name,uid,kind,size,sub,**kw):return dict(name=name,uuid=uid,type=kind,size=size,sub_type=sub,required_tags=[],version='v',**kw)
        self.data={'ships':[dict(name='Test',version='v',ports=[port('Rack','MissileLauncher',3,'MissileRack',equipped_item_uuid='rack'),port('Mount','Turret',3,'GunTurret',equipped_item_uuid='mount')])],
        'items_MissileLauncher':[item('Rack','rack','MissileLauncher',3,'MissileRack',max_missiles=2,ports=[port('L','Missile',2,'Missile'),port('R','Missile',2,'Missile')])],
        'items_Turret':[item('Mount','mount','Turret',3,'GunTurret',ports=[port('Gun','WeaponGun',2,'Gun')])],
        'items_WeaponGun':[item('Gun','gun','WeaponGun',2,'Gun',vehicle_weapon={'rpm':60,'damage':{'alpha_total':100,'sustained_60s':50}})],
        'items_Missile':[item('A','a','Missile',2,'Missile',missile={'damage_total':100,'lock_time':3,'signal_type':'Infrared'}),item('B','b','Missile',2,'Missile',missile={'damage_total':80,'lock_time':1,'signal_type':'CrossSection'}),item('Big','big','Missile',3,'Missile',missile={'damage_total':1000,'lock_time':0,'signal_type':'Infrared'})]}
        self.ingest()
    def ingest(self):
        p=self.root/'data.json';p.write_text(json.dumps(self.data));self.kb.ingest(p)
    def test_nested_template(self):
        self.assertIn('Gun:',assembly_ports(self.kb,'Test','Mount','Turret','Mount'))
        self.assertIn('Gun:',assembly_ports(self.kb,'Test','Mount','Turret','stock'))
        self.assertIn('Gun:',assembly_ports(self.kb,'Test','Mount','Turret','uuid:mount'))
        self.assertIn('passes documented parent and immediate-child',assembly_check(self.kb,'Test','Mount','Turret','Mount','Gun','WeaponGun','Gun'))
    def test_parent_and_child_rejection(self):
        with self.assertRaises(ValueError):assembly_check(self.kb,'Test','Mount','MissileLauncher','Rack','L','Missile','A')
        with self.assertRaises(ValueError):assembly_check(self.kb,'Test','Rack','MissileLauncher','Rack','L','Missile','Big')
        self.data['items_WeaponGun'][0]['version']='old';self.ingest()
        with self.assertRaises(ValueError):assembly_check(self.kb,'Test','Mount','Turret','Mount','Gun','WeaponGun','Gun')
    def test_firing_cycle(self):
        self.assertEqual(firing_model(10,60,3,1,1,100,50),(6,300))
        self.assertEqual(firing_model(100,60,3,0,0,100,100),(3,300))
        self.assertEqual(firing_model(0.5,60,3,1,0,100,100),(0,0))
        self.assertIn('6 shots; expected nominal damage 300',weapon_cycle(self.kb,'Gun',10,3,1,1,50))
        with self.assertRaises(ValueError):weapon_cycle(self.kb,'Gun',10,3.5,1,1,50)
    def test_missile_rankings(self):
        self.assertIn('nominal summed damage: 200',missile_plan(self.kb,'Test','any','damage'))
        self.assertIn('nominal summed damage: 160',missile_plan(self.kb,'Test','any','lock'))
        self.assertIn('nominal summed damage: 160',missile_plan(self.kb,'Test','CrossSection','damage'))
        self.assertNotIn('Big',missile_plan(self.kb,'Test','any','damage'))
    def test_missile_unresolved(self):
        self.data['items_MissileLauncher'][0]['max_missiles']=3;self.ingest()
        self.assertIn('Candidate slots: 0',missile_plan(self.kb,'Test','any','damage'))
        self.data['items_MissileLauncher'][0]['max_missiles']=2;self.data['items_MissileLauncher'][0]['version']='old';self.ingest()
        self.assertIn('unresolved stock rack',missile_plan(self.kb,'Test','any','damage'))
    def test_command(self):
        self.assertIn('Candidate slots: 2',command(self.kb,'/missile-plan Test | any | damage'))
        self.assertIn('Advisor input:',command(self.kb,'/weapon-cycle Gun'))
