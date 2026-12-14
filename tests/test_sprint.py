import hashlib,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.delta import manifest,apply_delta,generate_delta
from sc_copilot.knowledge_history import rollback_latest,history
from sc_copilot.sprint import parse_plan,model_evidence,optimal_schedule,relevant_history,missile_scenario,industry_cycle
from sc_copilot.fuel_routes import solve
from sc_copilot.index_refresh import fetch_index,export_index
from sc_copilot.intelligence import preferences
from sc_copilot.gameplay import command

class Opener:
    def __init__(self,pages):self.pages=iter(pages);self.urls=[]
    def open(self,req,timeout):self.urls.append(req.full_url);return io.BytesIO(json.dumps(next(self.pages)).encode())

def page(rows,n=1,total=None,last=1):return {'data':rows,'meta':{'current_page':n,'last_page':last,'total':len(rows) if total is None else total}}

class SprintTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root=Path(t.name)
    def kb(self,name,rows):
        k=Knowledge(self.root/(name+'.sqlite'));p=self.root/(name+'.json');p.write_text(json.dumps(rows));k.ingest(p);return k
    def test_atomic_undo_preserves_player_history(self):
        a=self.kb('a',{'ships':[{'name':'Gladius'}],'locations':[{'name':'A'}]});b=self.kb('b',{'ships':[{'name':'Arrow'}],'new':[{'name':'N'}]})
        old=manifest(a);a.remember('hello','there');p=self.root/'delta.json';r=generate_delta(a,b,p);apply_delta(a,p,r['sha256']);self.assertEqual(manifest(a),manifest(b));self.assertIn('applied',history(a));rollback_latest(a);self.assertEqual(manifest(a),old);self.assertEqual(a.history(),[('hello','there')]);self.assertIn('rolled back',history(a))
        with self.assertRaises(ValueError):rollback_latest(a)
    def test_refuse_mutated_undo_and_clear_on_import(self):
        a=self.kb('a',{'ships':[{'name':'A'}]});b=self.kb('b',{'ships':[{'name':'B'}]});p=self.root/'delta.json';r=generate_delta(a,b,p);apply_delta(a,p,r['sha256']);
        with a.connect() as db:db.execute("UPDATE records SET body='{}' WHERE category='ships'")
        with self.assertRaises(ValueError):rollback_latest(a)
        a.ingest(self.root/'a.json');self.assertIn('No retained',history(a))
    def test_failed_delta_no_undo(self):
        a=self.kb('a',{'ships':[{'name':'A'}]});b=self.kb('b',{'ships':[{'name':'B'}]});p=self.root/'delta.json';r=generate_delta(a,b,p)
        with patch('sc_copilot.knowledge_history.MAX_BYTES',1):
            with self.assertRaises(ValueError):apply_delta(a,p,r['sha256'])
        self.assertIn('No retained',history(a));self.assertEqual(a.search('A'),[]) # stopword; check manifest against source
        self.assertNotEqual(manifest(a),manifest(b))
    def test_read_only_plan(self):
        self.assertEqual(parse_plan('{"calls":[{"tool":"ship","args":["Gladius"]},{"tool":"ship","args":["Gladius"]}]}'),['/ship Gladius'])
        for raw in ['{"calls":[{"tool":"/hangar-add","args":["A"]}]}','{"calls":[{"tool":"ship","args":["A | B"]}]}','{"calls":[{"tool":"ship","args":["A\\n/clear"]}]}','{"calls":[{"tool":"ship","args":[]}]}']:
            with self.assertRaises(ValueError):parse_plan(raw)
    def test_model_synthesis_and_memory(self):
        k=self.kb('a',{'ships':[{'name':'Gladius','version':'v'}]})
        class Fake(Ollama):
            def __init__(self):
                super().__init__(performance='balanced');self.calls=[]
            def chat(self,m):
                self.calls.append(m)
                return '{"calls":[{"tool":"ship","args":["Gladius"]},{"tool":"loadout","args":["Gladius"]}]}' if len(self.calls)==1 else 'Local response'
        for i in range(6):k.remember('Gladius old context' if i==0 else 'unrelated '+str(i),'old')
        preferences(k,'tools','on');preferences(k,'memory','on');p=Fake();r=answer('What can Gladius do for me?',k,p);self.assertEqual(len(p.calls),2);self.assertIn('/loadout Gladius',r);self.assertIn('Older conversation excerpts',str(p.calls[-1]));self.assertEqual(len(relevant_history(k,'Gladius')),1)
    def test_optimal_schedule_prerequisite(self):
        tasks=[('A',4,0,''),('B',6,100,'A'),('C',5,50,'')];self.assertEqual(optimal_schedule(tasks,10),(10,100,('A','B')));self.assertEqual(optimal_schedule([('A',1,3,'B'),('B',1,3,'A')],10),(0,0,()))
    def test_game_scenarios(self):
        self.assertIn('remaining shield 300.00',missile_scenario('1000','2','75','80','1500'));self.assertIn('12,000.00',industry_cycle('mining','20','70','1000','2000','30','20','60'))
        with self.assertRaises(ValueError):missile_scenario('1','1.5','10','10','10')
    def test_industry_cycle_break_even_and_time_allocation(self):
        report=industry_cycle('mining','20','70','1000','2000','30','20','50')
        for phrase in ('Gross proceeds 14,000.00','entered expenses 2,000.00','modeled yield loss 6.00 SCU','net sales margin 85.71%','Break-even sale price 142.86','break-even recovery yield 10.00%','extraction/work 30 min (30.0%)','travel 20 min (20.0%)','processing 50 min (50.0%)'):
            self.assertIn(phrase,report)
        report=industry_cycle('salvage','10','100','100','1500','10','0','0')
        self.assertIn('150.00% (above 100%; cannot break even',report)
        report=industry_cycle('salvage','0','100','0','100','10','0','0')
        self.assertIn('unavailable (no sellable output)',report)
        self.assertIn('unavailable (zero input or sale price)',report)

    def test_fuel_route_and_reserve(self):
        e=[('A','B',2,60),('B','C',2,60),('A','C',10,70)]
        self.assertEqual(solve(e,{'B':1},'A','C',100,100,20)[:2],(5,40));self.assertEqual(solve(e,{},'A','C',100,100,20)[:2],(10,30));self.assertIsNone(solve(e,{},'A','C',100,40,20))
    def test_fuel_commands(self):
        k=self.kb('a',{'locations':[{'name':'A'},{'name':'B'},{'name':'C'}]});command(k,'/fuel-edge-set A | B | 2 | 60');command(k,'/fuel-edge-set B | C | 2 | 60');command(k,'/refuel-set B | 1');self.assertIn('5 min',command(k,'/fuel-route A | C | 100 | 100 | 20'))
    def test_fuel_trip_earnings_with_refuel_and_reserve(self):
        k=self.kb('trip',{'locations':[{'name':'A'},{'name':'B'},{'name':'C'}]})
        command(k,'/fuel-edge-set A | B | 2 | 60')
        command(k,'/fuel-edge-set B | C | 2 | 60')
        query='/fuel-trip-estimate A | C | 100 | 100 | 20 | 1000 | 200 | 100 | 5'
        self.assertIn('earnings estimate withheld',command(k,query))
        command(k,'/refuel-set B | 1')
        report=command(k,query)
        for phrase in ('Travel and refueling 5 min; work 5 min; total 10 min','arrival fuel 40 ticks; reserve 20 ticks','estimated net 1,100.00 aUEC','6,600.00 aUEC/hour','Refuel at B','return route'):
            self.assertIn(phrase,report)
        self.assertIn('earnings estimate withheld',command(k,query.replace('100 | 100 | 20','100 | 100 | 50')))
        self.assertIn('Advisor input',command(k,query.replace('| 100 | 5','| -100 | 5')))

    def test_round_trip_joint_search_not_greedy(self):
        edges=[('A','B',1,80),('A','C',2,10),('C','B',2,10),('B','A',2,30)]
        self.assertEqual(solve(edges,{},'A','B',100,100,20)[:2],(1,20))
        r=solve(edges,{},'A','B',100,100,20,round_trip_work=(3,20))
        self.assertEqual(r[:2],(9,30))
        self.assertIn('Mission work at B: 3 min, 20 fuel ticks',r[2])
        r=solve(edges,{'B':1},'A','B',100,100,20,round_trip_work=(3,20))
        self.assertEqual(r[:2],(7,50))
        self.assertIn('Refuel at B: 1 min',r[2])
        self.assertIsNone(solve(edges[:-1],{},'A','B',100,100,20,round_trip_work=(3,20)))
        self.assertIsNone(solve(edges,{},'A','B',100,100,20,round_trip_work=(3,81)))

    def test_round_trip_command(self):
        k=self.kb('roundtrip',{'locations':[{'name':'A'},{'name':'B'}]})
        command(k,'/fuel-edge-set A | B | 2 | 30')
        command(k,'/fuel-edge-set B | A | 2 | 30')
        query='/fuel-round-trip A | B | 100 | 100 | 20 | 5 | 10'
        report=command(k,query)
        self.assertIn('9 min including mission work',report)
        self.assertIn('return fuel 30 ticks; minimum reserve 20',report)
        self.assertIn('No feasible round trip',command(k,query.replace('| 5 | 10','| 5 | 30')))
        self.assertIn('Advisor input',command(k,query.replace('| 5 | 10','| 5 | 0.5')))

    def test_round_trip_deadline_joint_search(self):
        edges=[('A','B',1,80),('A','C',2,10),('C','B',2,10),('B','A',2,30)]
        self.assertEqual(solve(edges,{},'A','B',100,100,20,round_trip_work=(3,20),work_deadline=7,return_deadline=9)[:2],(9,30))
        self.assertIsNone(solve(edges,{},'A','B',100,100,20,round_trip_work=(3,20),work_deadline=6,return_deadline=9))
        self.assertIsNone(solve(edges,{},'A','B',100,100,20,round_trip_work=(3,20),work_deadline=7,return_deadline=8))
        self.assertEqual(solve(edges,{'B':1},'A','B',100,100,20,round_trip_work=(3,20),work_deadline=5,return_deadline=7)[:2],(7,50))

    def test_round_trip_earnings_deadlines_command(self):
        k=self.kb('roundtrip-profit',{'locations':[{'name':'A'},{'name':'B'}]})
        command(k,'/fuel-edge-set A | B | 2 | 30')
        command(k,'/fuel-edge-set B | A | 2 | 30')
        query='/fuel-round-trip-estimate A | B | 100 | 100 | 20 | 5 | 10 | 7 | 11 | 1000 | 200 | 100'
        report=command(k,query)
        for phrase in ('Total 9 min','return deadline slack 2 min','return fuel 30 ticks','estimated net 1,100.00 aUEC','7,333.33 aUEC/hour'):
            self.assertIn(phrase,report)
        self.assertIn('earnings estimate withheld',command(k,query.replace('| 7 | 11 |','| 6 | 11 |')))
        self.assertIn('earnings estimate withheld',command(k,query.replace('| 7 | 11 |','| 7 | 8 |')))
        self.assertIn('Advisor input',command(k,query.replace('| 7 | 11 |','| 0 | 11 |')))

    def test_metadata_archive_separate(self):
        k=self.kb('a',{'comm_links':[{'id':'1','title':'A','translations':'rich content'}]});o=Opener([page([{'id':1,'title':'New','translations':'archive body'}])]);p=self.root/'index.json';export_index(k,'comm_links_index','',p,opener=o);apply_delta(k,p,hashlib.sha256(p.read_bytes()).hexdigest());self.assertIn('comm_links',manifest(k));self.assertIn('comm_links_index',manifest(k));self.assertNotIn('archive body',p.read_text());self.assertNotIn('version=',o.urls[0]);rollback_latest(k);self.assertNotIn('comm_links_index',manifest(k))
    def test_commodity_versions_and_pagination(self):
        rows=fetch_index('commodities_index','v',opener=Opener([page([{'uuid':'1','name':'Gold'}])]),pause=0);self.assertEqual(rows[0]['requested_version'],'v');self.assertNotIn('version',rows[0]);
        with self.assertRaises(ValueError):fetch_index('commodities_index','v',opener=Opener([page([{'uuid':'1','name':'Gold','version':'wrong'}])]),pause=0)
        with self.assertRaises(ValueError):fetch_index('galactapedia_index','',opener=Opener([page([{'id':'1','title':'A'}],1,2,2),page([{'id':'1','title':'A'}],2,2,2)]),pause=0)
