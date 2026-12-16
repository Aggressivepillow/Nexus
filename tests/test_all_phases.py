import hashlib, json, socket, tempfile, threading, time, unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.engineering import simulate, optimize, decode
from sc_copilot.gameplay import command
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
