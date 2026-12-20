import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge,Ollama,answer,adaptive_mode
from sc_copilot.intelligence import preferences
from sc_copilot.wddm import parse
from sc_copilot.model_policy import choose,GIB
from sc_copilot.model_diagnostics import lifecycle,compare_models

A='luid_0x00000000_0x00000001'
B='luid_0x00000000_0x00000002'
MODELS={'qwen2.5:3b':2*GIB,'qwen2.5:7b':5*GIB,'qwen2.5:14b':9*GIB,'qwen2.5:32b':20*GIB}


def devices():
    return [{'adapter':A,'dedicated_used_bytes':12*GIB,'busiest_engine_percent':96},
            {'adapter':B,'dedicated_used_bytes':GIB,'busiest_engine_percent':10}]


def profile(**updates):
    return {'workload':'gameplay','performance':'deep','gpu_adapter':B,'gpu_bound':'on',
            'vram_total':'12','vram_reserve':'2','ai_gpu':'shared',**updates}


class ManagedModelTests(unittest.TestCase):
    def test_wddm_groups_engines_and_adapters(self):
        payload={'memory':[{'Name':A+'_phys_0','DedicatedUsage':100},
                           {'Name':B+'_phys_0','DedicatedUsage':200}],
                 'engines':[{'Name':'pid_1_'+A+'_phys_0_eng_0_engtype_3D','UtilizationPercentage':30},
                            {'Name':'pid_2_'+A+'_phys_0_eng_0_engtype_3D','UtilizationPercentage':40},
                            {'Name':'pid_1_'+A+'_phys_0_eng_1_engtype_Copy','UtilizationPercentage':20}]}
        rows=parse(payload)
        self.assertEqual(rows[0]['busiest_engine_percent'],70)
        self.assertEqual(rows[1]['dedicated_used_bytes'],200)
        self.assertIsNone(rows[1]['busiest_engine_percent'])
        payload['memory'][0]['DedicatedUsage']=-1
        with self.assertRaises(ValueError):parse(payload)

    def test_dedicated_secondary_and_unknown_adapter(self):
        selected,_=choose(profile(),48*GIB,devices(),MODELS,20)
        self.assertEqual(selected,('qwen2.5:7b','balanced',4,-1))
        for p in (profile(gpu_adapter=''),profile(gpu_bound='off'),profile(gpu_adapter=A)):
            self.assertIsNone(choose(p,48*GIB,devices(),MODELS,20)[0])

    def test_reservations_and_cpu_pressure(self):
        self.assertIsNone(choose(profile(),16*GIB,devices(),MODELS,20)[0])
        self.assertIsNone(choose(profile(),None,devices(),MODELS,20)[0])
        self.assertEqual(choose(profile(),48*GIB,devices(),MODELS,96)[0][1],'light')
        self.assertEqual(choose(profile(),48*GIB,devices(),{'qwen2.5:3b':2*GIB},20)[0][1],'light')
        self.assertIsNone(choose(profile(vram_reserve='12'),48*GIB,devices(),MODELS,20)[0])

    def test_explicit_desktop_cpu_hybrid_deep(self):
        p=profile(workload='desktop',hybrid='on',gpu_layers='0',gpu_bound='off',cpu_threads='8')
        self.assertEqual(choose(p,48*GIB,[],MODELS,20)[0],('qwen2.5:32b','deep',8,0))
        self.assertIsNone(choose(profile(hybrid='on',gpu_layers='0'),48*GIB,devices(),MODELS,20)[0])
        self.assertEqual(adaptive_mode('deep',12*GIB),'quality')
        self.assertEqual(adaptive_mode('deep',5*GIB),'balanced')

    def test_managed_answer_and_explicit_limits(self):
        with tempfile.TemporaryDirectory() as temp:
            kb=Knowledge(Path(temp)/'kb.sqlite')
            preferences(kb,'workload','gameplay')
            preferences(kb,'performance','deep')
            def chat(inner,messages):
                self.assertEqual(inner.model,'qwen2.5:7b')
                self.assertEqual(inner.options,{'num_thread':4,'num_gpu':10})
                self.assertEqual(inner.performance[2],0)
                return 'fixture'
            with patch('sc_copilot.model_policy.resolve',return_value=(('qwen2.5:7b','balanced',4,10),'fixture')),patch.object(Ollama,'chat',chat):
                result=answer('Explain shield mechanics',kb,Ollama())
                self.assertIn('qwen2.5:7b / balanced',result)
            with patch('sc_copilot.model_policy.resolve',return_value=(None,'unknown GPU')),patch.object(Ollama,'chat',side_effect=AssertionError('must stay offline')):
                self.assertIn('Managed model policy: offline',answer('Explain shield mechanics',kb,Ollama()))

    def test_explicit_lifecycle_transport(self):
        class Opener:
            def open(inner,request,timeout):
                self.assertEqual(request.full_url,'http://127.0.0.1:11434/api/generate')
                self.assertEqual(json.loads(request.data)['keep_alive'],0)
                return io.BytesIO(b'{"done":true}')
        result=lifecycle('qwen2.5:3b',False,opener=Opener(),inventory=MODELS)
        self.assertEqual(result['request'],'unload')
        with self.assertRaises(ValueError):lifecycle('not-installed',True,opener=Opener(),inventory=MODELS)

    def test_comparison_skips_resident_and_cleans_up(self):
        class Fake:
            def __init__(self):self.responses=iter(['42 [1]','UNKNOWN','17 [1]','31 [1]'])
            def chat(self,messages):return next(self.responses)
        unloaded=[]
        result=compare_models(inventory={k:MODELS[k] for k in ('qwen2.5:3b','qwen2.5:7b')},provider_factory=lambda *_:Fake(),
                              cleanup=unloaded.append,running={'qwen2.5:3b'})
        self.assertEqual(unloaded,['qwen2.5:7b'])
        self.assertEqual(result['models'][1]['quality']['passed'],4)

    def test_gameplay_generation_and_cpu_budget(self):
        from sc_copilot.model_policy import managed_budget
        self.assertEqual(managed_budget((8192,650,'1m'),{'workload':'gameplay'}),(8192,350,0))
        self.assertEqual(managed_budget((8192,650,'1m'),{'workload':'gameplay','verbosity':'low'}),(8192,180,0))
        self.assertEqual(managed_budget((4096,350,'0'),{'workload':'gameplay','verbosity':'high'}),(4096,350,0))
        self.assertEqual(managed_budget((16384,1500,'3m'),{'workload':'desktop'}),(16384,1500,0))
        self.assertEqual(choose(profile(cpu_threads='16'),48*GIB,devices(),MODELS,20)[0][2],4)
        self.assertEqual(choose(profile(cpu_threads='16'),48*GIB,devices(),MODELS,90)[0][2],2)
        self.assertEqual(choose(profile(workload='desktop',cpu_threads='8'),48*GIB,devices(),MODELS,20)[0][2],8)
