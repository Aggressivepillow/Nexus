import unittest,tempfile,json,io
from pathlib import Path
from sc_copilot.core import Knowledge,answer
from sc_copilot.mission_tools import spread
from sc_copilot.replay import demo,replay_file
from sc_copilot.wiki_refresh import fetch_vehicles,export_vehicle_delta
from sc_copilot.settings import validate

class PriorityBatch(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.kb=Knowledge(self.root/'db.sqlite')
    def ask(self,q):return answer(q,self.kb,None)
    def ingest(self,data):
        p=self.root/'kb.json';p.write_text(json.dumps(data));self.kb.ingest(p)
    def test_training_and_alias(self):
        self.assertIn('Arena Commander',self.ask('/training pvp'));self.assertIn('undetectable',self.ask('go dark'));self.assertIn('No input',self.ask('ship lights on'))
    def test_bindings(self):
        self.ask('/keybind-set lights | L');self.assertIn('lights: L',self.ask('/keybinds'));self.ask('/keybind-clear lights');self.assertIn('No local',self.ask('/keybinds'))
    def test_standing(self):
        self.ingest({'missions':[dict(title='Salvage A',released=True,illegal=False,faction={'name':'Guild'},min_standing=0,max_standing=10,reward_min=20),dict(title='Salvage B',released=True,illegal=False,faction={'name':'Guild'},min_standing=11,max_standing=20)]});self.ask('/standing-set Guild | 5');out=self.ask('/missions-standing salvage');self.assertIn('within entered bounds',out);self.assertIn('outside entered bounds',out)
    def test_standing_tiers(self):
        self.ingest({'missions':[dict(title='Salvage A',released=True,illegal=False,faction={'name':'Guild'},min_standing={'name':'Neutral','min_reputation':0},max_standing={'name':'Junior','min_reputation':800})]});self.ask('/standing-set Guild | 5');self.assertIn('lower tier threshold met; upper tier unverified',self.ask('/missions-standing salvage'))
    def test_spread(self):
        common={'commodity_name':'Gold','game_version':'v'};rows=[dict(common,terminal_name='A',price_buy=10,scu_buy=5),dict(common,terminal_name='B',price_sell=20,scu_sell=4),dict(common,terminal_name='C',game_version='old',price_sell=100,scu_sell=10)];out=spread(rows,'Gold','v',10,100,2);self.assertIn('4 SCU',out);self.assertIn('38.00',out);self.assertNotIn('→ C',out)
    def test_fuel_combo(self):
        self.assertIn('Before leg 2',self.ask('/fuel-legs 100 | 20 | 60,40'));self.assertIn('exceeds',self.ask('/fuel-legs 100 | 20 | 90'));self.assertIn('10,500.00',self.ask('/combo 10000 | 1000 | 500 | 30'))
    def test_replay_and_voice(self):
        p=self.root/'Game.log';p.write_text('<2026-01-01T00:00:00Z> <Remote Disconnect> cause=30000 private=SECRET\n');out=replay_file(p);self.assertIn('30000',out);self.assertNotIn('SECRET',out);self.assertIn('synthetic',demo());self.assertIn('Gunner:',self.ask('/crew-sample'));self.assertIn('piper_veteran',validate({}))
    def test_vehicle_refresh(self):
        class Opener:
            def __init__(self,version='v'):self.version=version;self.calls=0
            def open(self,request,timeout):
                self.calls+=1;return io.BytesIO(json.dumps({'data':[{'uuid':str(self.calls),'name':'Ship','version':self.version,'ports':[]}],'meta':{'current_page':self.calls,'last_page':2,'total':2}}).encode())
        self.assertEqual(len(fetch_vehicles('v',opener=Opener(),pause=0)),2)
        with self.assertRaises(ValueError):fetch_vehicles('v',opener=Opener('old'),pause=0)
        p=self.root/'delta.json';out=export_vehicle_delta(self.kb,'v',p,opener=Opener());self.assertIn('No knowledge changed',out);self.assertEqual(len(json.loads(p.read_text())['categories']['ships']['records']),2)
