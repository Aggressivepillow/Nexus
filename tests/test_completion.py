import io,json,tempfile,unittest,time
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge,answer
from sc_copilot.gameplay import command
from sc_copilot.completion import audit,refresh_plan
from sc_copilot.crew_secure import generate_key,export_board,receive_board,remote_boards
from sc_copilot.wiki_refresh import discover_default_version

class CompletionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.kb=Knowledge(self.root/'kb.sqlite')
    def ingest(self,data):
        p=self.root/'kb.json';p.write_text(json.dumps(data));self.kb.ingest(p)
    def test_audit_duplicates_conflicts(self):
        a={'name':'A','uuid':'a','version':'v'}
        self.ingest({'ships':[a,a,dict(a,health=2),dict(a,uuid='b')],'items_Shield':[{'name':'B','type':'WeaponGun'}]})
        report=audit(self.kb);self.assertEqual(report['total'],5);self.assertEqual(report['exact_duplicate_rows'],1);self.assertEqual(report['conflicting_id_groups'],1);self.assertEqual(report['name_collision_groups'],1);self.assertEqual(report['category_type_mismatch'],1)
        self.assertEqual(audit(self.kb)['total'],5)
    def test_refresh_plan(self):
        self.ingest({'ships':[{'name':'A','version':'v'}],'lore':[{'name':'B'}],'items_Shield':[{'name':'C','version':'v2'}]})
        result=refresh_plan(self.kb,'v2');self.assertIn('Batch 1: ships',result);self.assertIn('manual validated source/adapter: lore',result);self.assertNotIn('items_Shield',result)
    def test_mission_lifecycle(self):
        self.assertIn('#1',command(self.kb,'/mission-add Salvage | 1000 | 20 | Guild'))
        self.assertIn('Invalid',command(self.kb,'/mission-state 1 | completed'))
        self.assertIn('active',command(self.kb,'/mission-state 1 | active'))
        self.assertIn('completed',command(self.kb,'/mission-state 1 | completed'))
        self.assertIn('1,000.00',command(self.kb,'/progress'));self.assertIn('completed: 1',answer('show my progress',self.kb,None))
        self.assertIn('Invalid',command(self.kb,'/mission-state 1 | active'))
    def test_scenario(self):
        self.ingest({'ships':[{'name':'A','version':'v','power':{'generation_segments':10,'used_segments_shields':8},'cooling':{'generation_segments':20,'used_segments_shields':12}}]})
        command(self.kb,'/build-create Test | A');r=command(self.kb,'/simulate-build Test | shields | 4 | -1');self.assertIn('margin -2.00',r);self.assertIn('margin +9.00',r);self.assertIn('Static scenario only',r)
        self.assertIn('unknown or invalid',command(self.kb,'/simulate-build Test | shields | -20 | 0'))
    def test_recommendation_and_routing(self):
        command(self.kb,'/mission-add Cargo | 100 | 20 | Guild');self.assertIn('Cargo',answer('what should i do next?',self.kb,None));self.assertIn('planned',answer('show my mission board',self.kb,None))
        self.assertIn('Cargo',answer('/briefing',self.kb,None))
    def test_secure_crew_and_replay(self):
        command(self.kb,'/crew-set Pilot | Player');command(self.kb,'/crew-ready Pilot | ready');path=self.root/'crew.sc-crew';key=generate_key();export_board(self.kb,path,key,'Sender')
        self.assertNotIn(b'Player',path.read_bytes());other=Knowledge(self.root/'other.sqlite')
        with self.assertRaises(ValueError):receive_board(other,path,generate_key())
        self.assertIn('received',receive_board(other,path,key));self.assertIn('Pilot: Player',remote_boards(other));self.assertNotIn('Player',command(other,'/crew-board'))
        with self.assertRaises(ValueError):receive_board(other,path,key)
        with patch('sc_copilot.crew_secure.time.time',return_value=time.time()+3700):self.assertIn('Expired',remote_boards(other))
    def test_discover_patch(self):
        class Opener:
            def __init__(self,p):self.p=p
            def open(self,req,timeout):return io.BytesIO(json.dumps(self.p).encode())
        payload={'data':[{'code':'4.8.0-LIVE.1234','is_default':True}],'meta':{'total':1}}
        self.assertEqual(discover_default_version(opener=Opener(payload)),'4.8.0-LIVE.1234')
        payload['meta']['total']=2
        with self.assertRaises(ValueError):discover_default_version(opener=Opener(payload))
    def test_reconcile_only_identical(self):
        from sc_copilot.completion import export_exact_duplicates
        from sc_copilot.delta import apply_delta
        import hashlib
        a={'name':'A','uuid':'a','version':'v'};self.ingest({'ships':[a,a,dict(a,health=2)]});p=self.root/'delta.json'
        self.assertIn('1 identical',export_exact_duplicates(self.kb,'ships',p));self.assertEqual(audit(self.kb)['total'],3)
        apply_delta(self.kb,p,hashlib.sha256(p.read_bytes()).hexdigest());r=audit(self.kb);self.assertEqual(r['total'],2);self.assertEqual(r['conflicting_id_groups'],1)
    def test_market_cache_expiry_and_failure(self):
        from sc_copilot.community_cache import save_quotes
        rows=[{'commodity_name':'Gold','terminal_name':'A','game_version':'v','price_buy':2,'scu_buy':10},{'commodity_name':'Gold','terminal_name':'B','game_version':'v','price_sell':4,'scu_sell':10}]
        save_quotes(self.kb,'Gold',rows);self.assertIn('A → B',command(self.kb,'/cached-spread Gold | v | 10 | 100 | 0'))
        with self.assertRaises(ValueError):save_quotes(self.kb,'Gold',[])
        self.assertIn('A → B',command(self.kb,'/cached-spread Gold | v | 10 | 100 | 0'))
        with patch('sc_copilot.community_cache.time.time',return_value=time.time()+3700):self.assertIn('No unexpired',command(self.kb,'/cached-spread Gold | v | 10 | 100 | 0'))
        command(self.kb,'/market-cache-clear');self.assertIn('No cache',command(self.kb,'/market-cache-status'))
    def test_local_notices(self):
        from sc_copilot.completion import local_notices
        from sc_copilot.intelligence import preferences
        self.ingest({'ships':[{'name':'A','version':'v'}],'locations':[{'name':'B','version':'v'}]})
        preferences(self.kb,'ship','A');preferences(self.kb,'location','B')
        command(self.kb,'/condition-set A | Cooler | 20 | 30');command(self.kb,'/threat-report B | medium | 10 | entered');command(self.kb,'/claim-set A | 1')
        first=local_notices(self.kb);self.assertEqual(len(first),2);self.assertEqual(first,local_notices(self.kb))
        later=local_notices(self.kb,time.time()+700);self.assertEqual(len(later),2);self.assertTrue(any('claim' in k for k in later));self.assertFalse(any('threat' in k for k in later))
