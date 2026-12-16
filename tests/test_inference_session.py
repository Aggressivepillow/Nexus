import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge, Ollama, answer
from sc_copilot.inference_metrics import InferenceSession, timing_summary
from sc_copilot.intelligence import preferences
from sc_copilot.model_diagnostics import benchmark_models

GIB=1024**3
AI='luid_0x00000000_0x00000002'
PROFILE={'performance':'deep','gpu_adapter':AI,'gpu_bound':'on','vram_total':'12',
         'vram_reserve':'2','ram_reserve':'16','cpu_threads':'8','context_cap':'4096','generation_cap':'128'}
SAMPLE={'ram_bytes':48*GIB,'cpu_percent':10,'adapters':[{'adapter':AI,'capacity_bytes':12*GIB,
         'dedicated_used_bytes':GIB,'busiest_engine_percent':10}]}
MODELS={'qwen2.5:3b':2*GIB,'qwen2.5:7b':5*GIB,'qwen2.5:14b':9*GIB,'qwen2.5:32b':20*GIB}


class InferenceSessionTests(unittest.TestCase):
    def test_opt_in_bounded_clear_and_metadata_only(self):
        session=InferenceSession(limit=2)
        self.assertIsNone(session.ticket())
        session.configure(True);ticket=session.ticket()
        for ms in (10,20,30):
            session.record(ticket,'fixture:local',4096,128,'ok',ms,ms+10,
                           {'generated_tokens_per_second':20,'prompt':'PRIVATE','total_duration_ms':100,'load_duration_ms':80})
        result=session.report()
        self.assertEqual(result['summary']['attempts'],2)
        self.assertEqual(result['summary']['median_request_ms'],25)
        self.assertEqual(result['summary']['median_tokens_per_second'],20)
        self.assertIn('loading',result['summary']['observation'])
        self.assertNotIn('PRIVATE',json.dumps(result))
        session.clear()
        session.record(ticket,'fixture:local',4096,128,'ok',1,2,{})
        self.assertEqual(session.report()['summary']['attempts'],0)
        session.configure(False);self.assertIsNone(session.ticket())

    def test_missing_metrics_and_failed_requests(self):
        result=timing_summary([{'status':'ok','request_ms':10,'server_metrics':{}},
                               {'status':'failed','request_ms':500,'server_metrics':{'generated_tokens_per_second':99}}])
        self.assertEqual(result['attempts'],2);self.assertEqual(result['successful'],1)
        self.assertEqual(result['median_request_ms'],10)
        self.assertIsNone(result['median_tokens_per_second'])

    def test_actual_admitted_model_and_private_exclusion(self):
        session=InferenceSession();session.configure(True)
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'db.sqlite')
            preferences(kb,'workload','gameplay');preferences(kb,'performance','deep')
            def chat(provider,messages):
                provider.last_metrics={'generated_tokens_per_second':25}
                return 'fixture response'
            with patch('sc_copilot.model_policy.resolve',return_value=(('qwen2.5:7b','balanced',4,-1),'fixture')),patch.object(Ollama,'chat',chat):
                answer('Explain shield mechanics',kb,Ollama(),inference_session=session)
                report=session.report()
                self.assertEqual(report['by_model_and_budget'][0]['model'],'qwen2.5:7b')
                self.assertEqual(report['by_model_and_budget'][0]['generation_cap'],350)
                preferences(kb,'private','on')
                answer('Explain shield mechanics again',kb,Ollama(),inference_session=session)
                self.assertEqual(session.report()['summary']['attempts'],1)

    def test_failed_and_offline_recording(self):
        session=InferenceSession();session.configure(True)
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'db.sqlite')
            with patch.object(Ollama,'chat',side_effect=OSError('unavailable')):
                self.assertIn('Local model unavailable',answer('Explain shield mechanics',kb,Ollama(),inference_session=session))
            self.assertEqual(session.report()['summary']['attempts'],1)
            self.assertEqual(session.report()['summary']['successful'],0)
            preferences(kb,'performance','offline')
            answer('Explain thruster mechanics',kb,Ollama(),inference_session=session)
            self.assertEqual(session.report()['summary']['attempts'],1)


class Benchmarks(unittest.TestCase):
    def factory(self, calls):
        class Fake(Ollama):
            def chat(self,messages):
                calls.append((self.model,self.performance,self.options))
                self.last_metrics={'generated_tokens_per_second':30}
                return ('42 [1]','UNKNOWN','17 [1]','31 [1]')[(len(calls)-1)%4]
        return lambda name,mode,threads,layers:Fake(name,mode,cpu_threads=threads,gpu_layers=None if layers==-1 else layers)

    def test_admission_and_real_budget_ceiling(self):
        calls=[]
        result=benchmark_models(PROFILE,inventory=MODELS,sample=lambda:SAMPLE,
                                observe=lambda:{'models':[]},provider_factory=self.factory(calls))
        self.assertEqual(len(calls),8)
        self.assertTrue(all(perf==(4096,128,0) for _,perf,_ in calls))
        self.assertEqual(result['models'][0]['quality']['passed'],4)
        self.assertEqual(result['models'][1]['timing']['median_tokens_per_second'],30)
        self.assertIn(result['fastest_passing_fixture_candidate']['model'],('qwen2.5:3b','qwen2.5:7b'))
        self.assertEqual(result['models'][2]['status'],'not admitted')
        self.assertEqual(result['models'][3]['status'],'not admitted')

    def test_resident_and_unverified_gpu_block_loading(self):
        calls=[]
        result=benchmark_models(PROFILE,inventory=MODELS,sample=lambda:SAMPLE,
                                observe=lambda:{'models':[{'name':'external'}]},provider_factory=self.factory(calls))
        self.assertIn('stopped',result['models'][0]['status']);self.assertEqual(calls,[])
        result=benchmark_models({**PROFILE,'gpu_bound':'off'},inventory=MODELS,sample=lambda:SAMPLE,
                                observe=lambda:{'models':[]},provider_factory=self.factory(calls))
        self.assertTrue(all(row['status']=='not admitted' for row in result['models']));self.assertEqual(calls,[])

    def test_changed_sample_stops_before_request(self):
        calls=[]
        samples=iter([SAMPLE,{**SAMPLE,'ram_bytes':GIB}])
        result=benchmark_models(PROFILE,inventory=MODELS,sample=lambda:next(samples),
                                observe=lambda:{'models':[]},provider_factory=self.factory(calls))
        self.assertEqual(calls,[])
        self.assertEqual(result['models'][0]['status'],'incomplete')
