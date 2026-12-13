import json
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.signature_advisor import quote_rows, signature, procurement, saved_signatures
from sc_copilot.joint_loadout import plan
from sc_copilot.sprint import parse_plan
from test_joint_loadout import item, port, delta

class SignatureTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.kb=Knowledge(self.root/'test.sqlite');self.now=datetime.now(timezone.utc)
        self.data={'ships':[dict(name='Test',version='v',power={'generation_segments':10,'used_segments_shields':8},cooling={'generation_segments':10,'used_segments_shields':8},signature={'ir_shields':10,'em_shields':20,'em_groups_shields':{'Shield':7}},cross_section={'length':12},ports=[port('PowerPlant','p'),port('Cooler','c'),port('Shield','s')])],
                   'items_PowerPlant':[item('PowerPlant','Plant','p',[delta('Generation','Power',10)],em=10),item('PowerPlant','Quiet plant','p2',[delta('Generation','Power',9)],em=5)],
                   'items_Cooler':[item('Cooler','Cooler','c',[delta('Conversion','Power',2,'Coolant',10)],em=10),item('Cooler','Quiet cooler','c2',[delta('Conversion','Power',2,'Coolant',10)],em=3)],
                   'items_Shield':[item('Shield','Shield','s',[delta('Conversion','Power',3,'Shield',10)],10,em=10)]}
        self.data['items_PowerPlant'][1]['uex_prices']={'purchase':[self.quote(1,'A',100),self.quote(2,'B',120)]}
        self.data['items_Cooler'][1]['uex_prices']={'purchase':[self.quote(2,'B',80),self.quote(3,'C',60)]}
        self.ingest()
    def quote(self,i,terminal,price,age=1,patch='v'):
        return dict(terminal_id=i,terminal_name=terminal,price_buy=price,date_updated=(self.now-timedelta(days=age)).isoformat(),game_version=patch)
    def ingest(self):
        p=self.root/'data.json';p.write_text(json.dumps(self.data));self.kb.ingest(p)
    def save(self):
        self.assertIn('Saved plan',command(self.kb,'/joint-save Quiet | Test | stealth | 0 | 0 | 0 | 0 | 2'))
    def test_stock_signature_and_unknown(self):
        r=signature(self.kb,'Test');self.assertIn('shields: IR 10; EM 20',r);self.assertIn('quantum: IR unknown; EM unknown',r);self.assertIn('cross-section height: unknown',r)
        self.assertEqual(parse_plan('{"calls":[{"tool":"ship_signatures","args":["Test"]}]}'),['/ship-signatures Test'])
    def test_stealth_joint_constraints(self):
        r=plan(self.kb,'Test','stealth',0,0,0,0,2);self.assertEqual(r['delta'][5],-12)
        self.assertEqual(plan(self.kb,'Test','stealth',2,0,0,0,2)['delta'][5],-7)
        self.save();self.assertIn('candidate ship detection signature remains unknown',saved_signatures(self.kb,'Quiet'))
    def test_quote_filters_and_conflicts(self):
        raw=[self.quote(1,'A',100,2),self.quote(1,'A',90),self.quote(2,'B',1,90),self.quote(3,'C',1,1,'old'),self.quote(4,'D',1,-1),self.quote(5,'E',10),self.quote(5,'E',11),self.quote(6,'F',0)]
        r=quote_rows({'version':'v','uex_prices':{'purchase':raw}},30,self.now)
        self.assertEqual([(q[0],q[2]) for q in r],[(1,90)])
        with self.assertRaises(ValueError):quote_rows({},2.5,self.now)
    def test_procurement_complete(self):
        self.save();r=procurement(self.kb,'Quiet',30);self.assertIn('160.00 aUEC',r);self.assertIn('B (terminal 2) — 200.00 aUEC',r)
        self.assertIn('100.00',command(self.kb,'/equipment-prices PowerPlant | Quiet plant | 30'))
    def test_partial_and_stale_plan(self):
        self.save();self.data['items_Cooler'][1]['uex_prices']={'purchase':[]};self.ingest()
        self.assertIn('Partial quoted subtotal: 100.00',procurement(self.kb,'Quiet',30));self.assertIn('Complete cost and single-terminal basket unknown',procurement(self.kb,'Quiet',30))
        self.data['items_Cooler'][1]['emission']['em_max']=2;self.ingest()
        with self.assertRaisesRegex(ValueError,'no longer matches'):procurement(self.kb,'Quiet',30)
