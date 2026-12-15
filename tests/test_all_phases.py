import hashlib, json, socket, tempfile, threading, time, unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.engineering import simulate, optimize, decode
from sc_copilot.gameplay import command
from sc_copilot.crew_peer import identity, boards, packet, send
from sc_copilot.crew_secure import generate_key, remote_boards
from sc_copilot.crew_sync import listen, transmit
from sc_copilot.operations import manual_plan
from sc_copilot.sprint import model_evidence
from sc_copilot.provider_details import export_next_details, detail_coverage
from sc_copilot.index_refresh import export_index
from sc_copilot.delta import apply_delta
from test_provider_details import Opener

class AllPhases(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.kb=Knowledge(self.root/'kb.sqlite')
        self.scenario={'power':10,'cooling':8,'seconds':10,'heat':6,'shield':20,'shield_max':100,'shield_regen':4,
          'systems':[{'name':'core','power':3,'cooling':2,'condition':100,'requires':[],'shield':False},
            {'name':'shield','power':5,'cooling':3,'condition':100,'requires':['core'],'shield':True},
            {'name':'extra','power':4,'cooling':1,'condition':100,'requires':['core'],'shield':False}]}
    def ingest(self,data):
        p=self.root/'base.json';p.write_text(json.dumps(data));self.kb.ingest(p)
    def apply(self,p):apply_delta(self.kb,p,hashlib.sha256(p.read_bytes()).hexdigest())
    def test_engineering_priority_and_regen(self):
        r=simulate(self.scenario);self.assertEqual(r['shield_final'],60);self.assertEqual(r['accumulated_heat'],30);self.assertEqual(r['power_remaining'],2);self.assertEqual(r['systems'][-1][1],'insufficient power')
        self.scenario['systems'][0]['condition']=0;r=simulate(self.scenario);self.assertEqual(r['shield_final'],20);self.assertEqual(r['systems'][1][1],'dependency unavailable')
    def test_profile_crud_and_invalid(self):
        self.assertIn('Saved',command(self.kb,'/engineering-save Trial | '+json.dumps(self.scenario)));self.assertEqual(command(self.kb,'/engineering-list'),'Trial');self.assertIn('shield_final: 60',command(self.kb,'/engineering-run Trial'))
        self.scenario['systems'][0]['requires']=['shield'];self.assertIn('Advisor input',command(self.kb,'/engineering-save Trial | '+json.dumps(self.scenario)));self.assertIn('shield_final: 60',command(self.kb,'/engineering-run Trial'));self.assertIn('Removed',command(self.kb,'/engineering-remove Trial'))
        with self.assertRaises(ValueError):decode('{"a":1,"a":2}')
    def test_joint_optimizer(self):
        def c(name,cost,power,cooling,score):return dict(name=name,cost=cost,power=power,cooling=cooling,score=score)
        obj={'budget':10,'power':7,'cooling':6,'groups':[[c('A',5,3,2,10),c('B',3,2,2,7)],[c('C',6,4,3,20),c('D',5,3,3,12)]]}
        self.assertIn('B, C',optimize(obj));obj['power']=1;self.assertIn('No candidate',optimize(obj))
        obj['budget']=True
        with self.assertRaises(ValueError):optimize(obj)
    def test_index_preserves_version_and_resumes(self):
        self.ingest({'commodities_index':[{'uuid':'x','name':'Old','requested_version':'v1'}]})
        p=self.root/'index.json';export_index(self.kb,'commodities_index','v2',p,opener=Opener([{'data':[{'uuid':'x','name':'New'}],'meta':{'last_page':1,'total':1,'current_page':1}}]));self.apply(p)
        self.assertEqual(detail_coverage(self.kb,'commodities_details','v1')['indexed'],1)
        self.assertEqual(detail_coverage(self.kb,'commodities_details','v2')['indexed'],1)
        d=self.root/'detail.json';export_next_details(self.kb,'commodities_details','v2',d,opener=Opener([{'data':{'uuid':'x','name':'New'}}]),pause=0);self.apply(d)
        self.assertEqual(detail_coverage(self.kb,'commodities_details','v2')['covered'],1);self.assertIn('No indexed',export_next_details(self.kb,'commodities_details','v2',self.root/'none.json'))
    def test_refined_model_is_bounded(self):
        self.ingest({'ships':[{'name':'Gladius'}]})
        class Fake:
            def __init__(self):self.n=0
            def chat(self,m):
                self.n+=1
                return '{"calls":[{"tool":"ship","args":["Gladius"]}]}' if self.n==1 else '{"calls":[{"tool":"ship","args":["Gladius"]},{"tool":"resources","args":["Gladius"]},{"tool":"loadout","args":["Gladius"]}]}'
        f=Fake();result=model_evidence(self.kb,f,'prepare',refine=True);self.assertEqual(f.n,2);self.assertEqual(result.count('/ship Gladius'),1);self.assertIn('/resources Gladius',result);self.assertIn('/loadout Gladius',result)
        class Bad(Fake):
            def chat(self,m):
                if self.n==0:return super().chat(m)
                return '{"calls":[{"tool":"/hangar-add","args":["Gladius"]}]}'
        self.assertIn('/ship Gladius',model_evidence(self.kb,Bad(),'prepare',refine=True))
    def test_continuous_loopback(self):
        src=Knowledge(self.root/'source.sqlite');manual_plan(src,'/crew-set',['pilot','Alice'])
        private,public=identity();receiver_private,receiver_public=identity()
        key=generate_key();ready=threading.Event();stop=threading.Event();out=[];errors=[]
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        def recv():
            try:out.append(listen(self.kb,'127.0.0.1',key,public,stop,seconds=30,port=port,ready=ready,receiver_private=receiver_private))
            except Exception as e:errors.append(e)
        t=threading.Thread(target=recv);t.start()
        try:
            # Bound attempts, not exact wall-clock throughput on a shared runner.
            # Signed receipts establish both updates were accepted before cancellation.
            self.assertTrue(ready.wait(5))
            result=transmit(src,'127.0.0.1',private,key,'Pilot',threading.Event(),seconds=20,interval=1,port=port,receiver_public=receiver_public,max_attempts=2)
            self.assertIn('2 sent',result)
            self.assertIn('2 signed acceptances verified, 0 unconfirmed',result)
            self.assertIn('End: attempt limit; 2 attempts',result)
        finally:stop.set();t.join(5)
        self.assertFalse(t.is_alive());self.assertEqual(errors,[]);self.assertIn('2 authenticated updates',out[0]);self.assertIn('Alice',boards(self.kb))
    def test_rejected_packet_then_valid(self):
        private,public=identity();key=generate_key();ready=threading.Event();stop=threading.Event();out=[]
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        t=threading.Thread(target=lambda:out.append(listen(self.kb,'127.0.0.1',key,public,stop,seconds=5,port=port,ready=ready)));t.start()
        try:
            self.assertTrue(ready.wait(2));send('127.0.0.1',b'invalid',port);send('127.0.0.1',packet(self.kb,private,key,'Pilot'),port)
            for _ in range(50):
                if 'Pilot' in boards(self.kb):break
                time.sleep(.02)
            self.assertIn('Pilot',boards(self.kb))
        finally:stop.set();t.join(4)
        self.assertFalse(t.is_alive());self.assertIn('1 authenticated updates, 1 rejected',out[0])
    def test_group_readiness_expiry(self):
        now=time.time()
        with self.kb.connect() as db:
            db.execute('CREATE TABLE remote_crew (sender TEXT PRIMARY KEY COLLATE NOCASE, created REAL NOT NULL, body TEXT NOT NULL)')
            db.execute('INSERT INTO remote_crew VALUES (?,?,?)',('peer',now,json.dumps([{'role':'Pilot','player':'Alice','state':'ready','observed':now-4000}])))
        self.assertIn('Alice — unknown',remote_boards(self.kb))
    def test_delta_nonfinite_rejected(self):
        from sc_copilot.delta import fingerprint
        self.ingest({'ships':[{'name':'Gladius'}]})
        with self.kb.connect() as db:before=fingerprint(db,'ships')
        p=self.root/'bad.json';p.write_text(json.dumps({'format':'sc-copilot-category-delta-v1','categories':{'ships':{'base_sha256':before,'records':[{'name':'bad','power':float('nan')}]}}}))
        with self.assertRaises(ValueError):self.apply(p)
        with self.kb.connect() as db:self.assertEqual(fingerprint(db,'ships'),before)
    def test_release_no_redirect(self):
        from unittest.mock import patch,MagicMock
        from sc_copilot.core import NoRedirect
        from sc_copilot.release import check_release
        opener=MagicMock();response=MagicMock();opener.open.return_value.__enter__.return_value=response
        response.read.return_value=b'{"tag_name":"v1.0.0"}'
        with patch('sc_copilot.release.urllib.request.build_opener',return_value=opener) as build:
            self.assertIn('newer',check_release());self.assertIsInstance(build.call_args.args[0],NoRedirect)
