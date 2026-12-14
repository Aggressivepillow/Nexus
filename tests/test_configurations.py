import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.configurations import capacitor,command,validate
from sc_copilot.desktop_tools import dashboard

class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.kb=Knowledge(self.root/'db.sqlite')
        def port(n,k,size=1,**kw):return dict(name=n,type=k,editable=True,sizes={'min':size,'max':size},compatible_types=[{'type':k}],port_tags=[],**kw)
        def item(n,k,**kw):return dict(name=n,uuid=n,type=k,size=1,version='v',required_tags=[],**kw)
        self.data={'ships':[dict(name='Test',version='v',ports=[port('Root','Turret',equipped_item_uuid='Outer'),port('Spare','Shield')])],
                   'items_Turret':[item('Outer','Turret',ports=[port('Inner','Turret')]),item('Inner','Turret',ports=[port('Gun','WeaponGun')])],
                   'items_WeaponGun':[item('Gun','WeaponGun',vehicle_weapon={'rpm':60,'damage':{'alpha_total':100}})]}
        self.tree=[dict(port='Root',kind='Turret',item='stock',children=[dict(port='Inner',kind='Turret',item='uuid:Inner',children=[dict(port='Gun',kind='WeaponGun',item='Gun',children=[])])])]
        self.ingest()
    def ingest(self):
        p=self.root/'data.json';p.write_text(json.dumps(self.data));self.kb.ingest(p)
    def check(self):return command(self.kb,'/configuration-check',['Test',json.dumps(self.tree)])
    def test_recursive(self):
        r=self.check();self.assertIn('3 explicitly checked',r);self.assertIn('Root / Inner / Gun',r);self.assertIn('Unspecified ports: 1',r)
    def test_invalid_child_and_duplicate(self):
        self.tree[0]['children'][0]['children'][0]['port']='Root'
        with self.assertRaises(ValueError):self.check()
        self.tree.append(self.tree[0])
        with self.assertRaises(ValueError):self.check()
    def test_cycle_and_size(self):
        self.tree[0]['children'][0]['item']='Outer'
        with self.assertRaisesRegex(ValueError,'cycle'):self.check()
        self.tree[0]['children'][0]['item']='Inner';self.data['items_WeaponGun'][0]['size']=2;self.ingest()
        with self.assertRaises(ValueError):self.check()
    def test_save_stale_and_export(self):
        self.assertIn('Saved configuration',command(self.kb,'/configuration-save',['Draft','Test',json.dumps(self.tree)]))
        with self.assertRaises(ValueError):command(self.kb,'/configuration-save',['draft','Test',json.dumps(self.tree)])
        self.assertIn('3 explicitly checked',command(self.kb,'/configuration-show',['Draft']))
        self.assertEqual(len(dashboard(self.kb,'Custom configurations')[1]),1)
        self.data['items_WeaponGun'][0]['vehicle_weapon']['rpm']=120;self.ingest()
        with self.assertRaisesRegex(ValueError,'source changed'):command(self.kb,'/configuration-show',['Draft'])
        self.assertEqual(json.loads(command(self.kb,'/configuration-export',['Draft']))['tree'],self.tree)
        self.assertEqual(command(self.kb,'/configuration-remove',['Draft']),'Removed configuration.')
    def scenario(self):
        return dict(seconds=3,capacity=2,initial=2,recharge=0,delay=0,weapons=[dict(name=n,weapon='Gun',count=1,energy_per_shot=1,hit=100) for n in ('First','Second')])
    def test_shared_pool(self):
        s=self.scenario();r=capacitor(self.kb,s);self.assertIn('Total expected nominal damage 200',r);self.assertIn('First (1 × Gun): 1 shots, 2 energy-blocked',r)
        s['capacity']=1;s['initial']=1;r=capacitor(self.kb,s);self.assertIn('Second (1 × Gun): 0 shots',r)
        s['recharge']=1;r=capacitor(self.kb,s);self.assertIn('Total expected nominal damage 300',r)
        s['delay']=2;r=capacitor(self.kb,s);self.assertIn('Total expected nominal damage 100',r)
    def test_fractional_capacitor_boundary(self):
        s=self.scenario();s['capacity']=0.3;s['initial']=0.3
        s['weapons']=s['weapons'][:1];s['weapons'][0]['energy_per_shot']=0.1
        r=capacitor(self.kb,s)
        self.assertIn('3 shots, 0 energy-blocked',r)
        self.assertIn('final pool 0/0.3',r)
        s['initial']=0.299
        self.assertIn('2 shots, 1 energy-blocked',capacitor(self.kb,s))

    def test_unknown_or_conflicting_equipment_versions(self):
        from sc_copilot.operations import assess_records
        ship=self.data['ships'][0];port=ship['ports'][0];item=self.data['items_Turret'][0]
        self.assertEqual(assess_records(ship,port,'Turret',item),([],[]))
        for invalid in ('Unknown','unknown',' ',123):
            with self.subTest(version=invalid):
                self.assertIn('patch',assess_records({**ship,'version':invalid},port,'Turret',{**item,'version':invalid})[1])
        self.assertIn('patch',assess_records(ship,port,'Turret',{**item,'game_version':'other'})[1])
        self.data['items_WeaponGun'][0]['game_version']='other';self.ingest()
        with self.assertRaises(ValueError):self.check()
        with self.assertRaises(ValueError):capacitor(self.kb,self.scenario())
        self.data['items_WeaponGun'][0].pop('game_version')
        for rows in self.data.values():
            for row in rows:row['version']='Unknown'
        self.ingest()
        with self.assertRaises(ValueError):self.check()
        with self.assertRaises(ValueError):capacitor(self.kb,self.scenario())

    def test_bounds(self):
        s=self.scenario();s['weapons'][0]['count']=True
        with self.assertRaises(ValueError):capacitor(self.kb,s)
        s=self.scenario();s['weapons'][0]['energy_per_shot']=float('nan')
        with self.assertRaises(ValueError):capacitor(self.kb,s)
        from unittest.mock import patch
        with patch('sc_copilot.configurations.MAX_EVENTS',1):
            with self.assertRaisesRegex(ValueError,'limit'):capacitor(self.kb,self.scenario())
    def test_router(self):
        from sc_copilot.gameplay import command as route
        self.assertIn('3 explicitly checked',route(self.kb,'/configuration-check Test | '+json.dumps(self.tree)))
        self.assertIn('Total expected nominal damage 200',route(self.kb,'/shared-capacitor '+json.dumps(self.scenario())))
