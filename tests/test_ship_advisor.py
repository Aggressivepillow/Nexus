import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.ship_advisor import component_plan
from sc_copilot.sprint import parse_plan

class ShipAdvisorTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.kb=Knowledge(self.root/'test.sqlite')
        def item(n,u,regen,mass,em,**kw):
            return dict(name=n,uuid=u,type='Shield',version='v',size=1,required_tags=[],shield={'regen_rate':regen,'max_health':100,'regen_delay':{'damage':6,'downed':12}},mass=mass,emission={'em_max':em},**kw)
        def port(name):return dict(name=name,type='Shield',editable=True,editable_children=False,ports=[],sizes={'min':1,'max':1},compatible_types=[{'type':'Shield'}],port_tags=[],equipped_item_uuid='stock')
        self.data={'ships':[{'name':'Test','version':'v','shield_hp':200,'power':{'generation_segments':10,'used_segments_shields':12,'used_segments_quantum':8},'ports':[port('L'),port('R')]}],'items_Shield':[item('Stock','stock',10,10,10),item('Fast','fast',20,15,15),item('Light','light',15,5,8),item('Unknown','unknown',50,None,2),item('Nested','nested',99,1,1,ports=[{'name':'child'}])]}
        self.ingest()
    def ingest(self):
        p=self.root/'data.json';p.write_text(json.dumps(self.data));self.kb.ingest(p)
    def test_constraints(self):
        r=component_plan(self.kb,'Test','Shield','regen',0,3,2)
        self.assertIn('20 stock → 35 candidate',r);self.assertIn('mass delta +0',r);self.assertIn('EM max delta +3',r);self.assertNotIn('Unknown',r);self.assertNotIn('Nested',r)
    def test_change_limit(self):
        r=component_plan(self.kb,'Test','Shield','regen',100,100,1);self.assertIn('20 stock → 30 candidate; changes 1',r)
        r=component_plan(self.kb,'Test','Shield','regen',100,100,0);self.assertIn('20 stock → 20 candidate; changes 0',r)
    def test_version_and_size_rejection(self):
        self.data['items_Shield'][1]['version']='old';self.data['items_Shield'][2]['size']=2;self.ingest()
        self.assertIn('changes 0',component_plan(self.kb,'Test','Shield','regen',100,100,2))
    def test_unresolved_port_and_fractional_limit(self):
        self.data['ships'][0]['ports'][1]['equipped_item_uuid']='missing';self.ingest()
        r=component_plan(self.kb,'Test','Shield','regen',100,100,2);self.assertIn('10 stock → 20 candidate',r);self.assertIn('unchanged, not included in totals): R',r)
        with self.assertRaises(ValueError):component_plan(self.kb,'Test','Shield','regen',100,100,1.5)
    def test_readiness_and_practice(self):
        r=command(self.kb,'/ship-readiness Test | combat');self.assertIn('power/shields: -2',r);self.assertIn('damage recharge delay=6 s',r);self.assertIn('cooling/shields: unknown',r);self.assertIn('not your installed configuration',r)
        self.assertIn('not patch-verified',command(self.kb,'/practice-plan data running'))
        self.assertEqual(parse_plan('{"calls":[{"tool":"ship_readiness","args":["Test","combat"]}]}'),['/ship-readiness Test | combat'])
    def test_search_limit(self):
        from unittest.mock import patch
        with patch('sc_copilot.ship_advisor.MAX_COMBINATIONS',1):
            with self.assertRaises(ValueError):component_plan(self.kb,'Test','Shield','regen',100,100,2)
    def test_natural_routing(self):
        from sc_copilot.intelligence import route_question
        self.assertIn('/ship-readiness Test | combat',route_question(self.kb,'Is Test ready for combat?',{}))
        self.assertIn('/practice-plan racing',route_question(self.kb,'Give me a practice plan for racing.',{}))
        self.assertIsNone(route_question(self.kb,'Is Test ready for combat and mining?',{}))
