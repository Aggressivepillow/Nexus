import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.joint_loadout import plan,online,digest,saved
from sc_copilot.gameplay import command
from sc_copilot.desktop_tools import dashboard
from sc_copilot.player_tools import player_records


def delta(kind,resource,rate,output=None,output_rate=None):
    return dict(type=kind,resource=resource,rate=rate,generated_resource=output,generated_rate=output_rate)


def item(kind,name,uid,deltas,regen=0,mass=1,em=1):
    return dict(type=kind,name=name,uuid=uid,version='v',size=1,required_tags=[],mass=mass,emission={'em_max':em},shield={'regen_rate':regen,'max_health':100},resource_network={'is_networked':True,'states':[{'name':'Online','deltas':deltas}]})


def port(kind,uid):
    return dict(name=kind,type=kind,editable=True,ports=[],sizes={'min':1,'max':1},compatible_types=[{'type':kind}],port_tags=[],equipped_item_uuid=uid)


class JointLoadoutTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.kb=Knowledge(self.root/'test.sqlite')
        self.data={'ships':[{'name':'Test','version':'v','power':{'generation_segments':10,'used_segments_shields':10},'cooling':{'generation_segments':8,'used_segments_shields':8},'ports':[port('PowerPlant','p'),port('Cooler','c'),port('Shield','s')]}],
                   'items_PowerPlant':[item('PowerPlant','Plant','p',[delta('Generation','Power',10)]),item('PowerPlant','New plant','p2',[delta('Generation','Power',14)])],
                   'items_Cooler':[item('Cooler','Cooler','c',[delta('Conversion','Power',2,'Coolant',8)]),item('Cooler','New cooler','c2',[delta('Conversion','Power',3,'Coolant',12)])],
                   'items_Shield':[item('Shield','Shield','s',[delta('Conversion','Power',3,'Shield',10),delta('Consumption','Coolant',2)],10),item('Shield','New shield','s2',[delta('Conversion','Power',6,'Shield',20),delta('Consumption','Coolant',4)],20)]}
        self.ingest()
    def ingest(self):
        p=self.root/'data.json';p.write_text(json.dumps(self.data));self.kb.ingest(p)
    def test_joint_dependencies(self):
        r=plan(self.kb,'Test','regen',0,0,0,0,3)
        self.assertEqual([p['item'] for p in r['ports']],['New plant','New cooler','New shield'])
        self.assertEqual(r['candidate'],[14,14,12,10]);self.assertEqual(r['delta'][6],10)
        # Without both generators, high-regen shield cannot meet both constraints.
        r=plan(self.kb,'Test','regen',0,0,0,0,2);self.assertEqual(r['delta'][6],0)
    def test_unknown_and_infeasible(self):
        self.data['items_Shield'][1]['resource_network']['states'][0]['deltas'][0]['type']='Mystery';self.ingest()
        self.assertEqual(plan(self.kb,'Test','regen',0,0,0,0,3)['delta'][6],0)
        with self.assertRaises(ValueError):plan(self.kb,'Test','regen',100,0,0,0,3)
        self.assertIsNone(online({'resource_network':{'is_networked':True,'states':[{'name':'Online','deltas':[delta('Generation',[] ,1)]}]}}))
    def test_stale_and_shopping_idempotent(self):
        result=command(self.kb,'/joint-save Example | Test | regen | 0 | 0 | 0 | 0 | 3');self.assertIn('Saved plan Example',result)
        r=saved(self.kb,'Example');token=digest(r)
        self.assertIn('Historical',command(self.kb,'/joint-show Example'))
        player_records(self.kb,'shopping','New shield','7')
        self.assertIn('updated',command(self.kb,'/joint-shopping Example | '+token))
        command(self.kb,'/joint-shopping Example | '+token)
        self.assertEqual(dict(player_records(self.kb,'shopping')),{'New cooler':'1','New plant':'1','New shield':'7'})
        self.data['items_Shield'][1]['shield']['regen_rate']=21;self.ingest()
        self.assertIn('changed',command(self.kb,'/joint-shopping Example | '+token))
    def test_dashboard_and_invalid_baseline(self):
        command(self.kb,'/joint-save Example | Test | regen | 0 | 0 | 0 | 0 | 3')
        headers,rows=dashboard(self.kb,'Loadout comparisons');self.assertIn('Historical snapshot',headers);self.assertTrue(any(r[3]=='Power demand' and r[5]==14 for r in rows))
        self.data['ships'][0]['power']['generation_segments']=9;self.ingest()
        with self.assertRaisesRegex(ValueError,'reconcile'):plan(self.kb,'Test','regen',0,0,0,0,3)
    def test_limit(self):
        from unittest.mock import patch
        with patch('sc_copilot.joint_loadout.MAX_COMBINATIONS',1):
            with self.assertRaisesRegex(ValueError,'limit'):plan(self.kb,'Test','regen',0,0,0,0,3)


    def test_owned_quantity_shared_across_ports(self):
        from sc_copilot.joint_loadout import _plan,ReadView
        ship=self.data['ships'][0]
        second=port('Shield','s');second['name']='Second shield';ship['ports'].append(second)
        ship['power']['generation_segments']=30;ship['power']['used_segments_shields']=15
        ship['cooling']['generation_segments']=20;ship['cooling']['used_segments_shields']=8
        self.ingest()
        owned=[{'kind':'Shield','uuid':'s2','quantity':1}]
        with self.kb.connect() as db:
            r=_plan(ReadView(db),'Test','regen',0,0,0,0,3,owned=owned)
            self.assertEqual(r['delta'][6],10)
            self.assertEqual(sum(p['uuid']=='s2' for p in r['ports']),1)
            owned[0]['quantity']=2
            r=_plan(ReadView(db),'Test','regen',0,0,0,0,3,owned=owned)
            self.assertEqual(r['delta'][6],20)
        output=command(self.kb,'/joint-owned-plan Test | regen | 0 | 0 | 0 | 0 | 3 | '+json.dumps(owned))
        self.assertIn('declared spare exact-patch UUID quantities',output)
        with self.kb.connect() as db:
            with self.assertRaises(ValueError):
                _plan(ReadView(db),'Test','regen',0,0,0,0,3,owned=[{'kind':'Shield','uuid':'wrong','quantity':1}])
