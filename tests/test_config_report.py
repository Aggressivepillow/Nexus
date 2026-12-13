import json,tempfile,unittest
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.configurations import command as config
from sc_copilot.config_report import command, route, budget_report
from sc_copilot.sprint import parse_plan

class ConfigReportTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.kb=Knowledge(self.root/'db.sqlite')
        quote=lambda price,id:dict(game_version='v',terminal_name=f'Terminal {id}',terminal_id=id,price_buy=price,date_updated=datetime.now(timezone.utc).isoformat())
        port=lambda n:dict(name=n,type='Shield',editable=True,sizes={'min':1,'max':1},compatible_types=[{'type':'Shield'}],port_tags=[],equipped_item_uuid='A')
        self.data={'ships':[dict(name='Test',version='v',ports=[port('L'),port('R')])], 'items_Shield':[dict(name='A',uuid='A',type='Shield',version='v',size=1,required_tags=[],mass=10,shield={'max_health':100,'regen_rate':5},uex_prices={'purchase':[quote(10,1),quote(15,2)]})]}
        self.tree=[dict(port='L',kind='Shield',item='stock',children=[]),dict(port='R',kind='Shield',item='stock',children=[])]
        self.ingest();config(self.kb,'/configuration-save',['Draft','Test',json.dumps(self.tree)])
    def ingest(self):
        p=self.root/'data.json';p.write_text(json.dumps(self.data));self.kb.ingest(p)
    def test_report(self):
        r=command(self.kb,'/configuration-report',['Draft','combat']);self.assertIn('2 explicit selections; 0 unspecified',r);self.assertIn('Shield capacity: known subtotal 200',r);self.assertIn('component EM max: known subtotal unknown; 2 unknown',r);self.assertIn('Whole-ship custom resource feasibility',r)
        self.assertEqual(parse_plan('{"calls":[{"tool":"configuration_report","args":["Draft","combat"]}]}'),['/configuration-report Draft | combat'])
    def test_budget_and_stale(self):
        r=command(self.kb,'/configuration-budget',['Draft','30','25']);self.assertIn('20.00',r);self.assertIn('within budget',r);self.assertIn('including stock selections',r)
        self.data['items_Shield'][0]['mass']=11;self.ingest()
        with self.assertRaisesRegex(ValueError,'source changed'):command(self.kb,'/configuration-report',['Draft','combat'])
    def test_route_integrated(self):
        graph={'start':0,'return':True,'legs':[[0,1,20],[1,0,20],[0,2,1],[2,0,1]]}
        r=command(self.kb,'/configuration-route',['Draft','30','40',json.dumps(graph)]);self.assertIn('32.00',r);self.assertIn('Terminal 2',r);self.assertNotIn('Terminal 1',r)
    def test_multistop_and_direction(self):
        d=Decimal;rows=[('A',1,{1:('One',d(10)),2:('Two',d(30))}),('B',1,{2:('Two',d(5))})];graph={'start':0,'return':False,'legs':[[0,1,2],[1,2,3],[0,2,20]]}
        self.assertIn('20.00',route(rows,100,graph));self.assertIn('No complete',route(rows,19,graph));graph['return']=True;self.assertIn('No complete',route(rows,100,graph));graph['legs'].append([2,0,4]);self.assertIn('24.00',route(rows,100,graph))
    def test_missing_and_bad_graph(self):
        rows=[('A',1,{})];self.assertIn('feasibility unknown',budget_report(rows,100))
        with self.assertRaises(ValueError):route(rows,100,{'start':0,'return':False,'legs':[]})
        with self.assertRaises(ValueError):route(rows,100,{'start':True,'return':False,'legs':[]})
        with self.assertRaises(ValueError):route(rows,100,{'start':0,'return':False,'legs':[[0,1,-1]]})
