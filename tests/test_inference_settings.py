import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.core import Knowledge, Ollama, answer
from sc_copilot.inference_settings import effective, values, DEFAULTS
from sc_copilot.intelligence import preferences, clear_preferences
from sc_copilot.model_policy import selectable_models, GIB


class InferenceSettingsTests(unittest.TestCase):
    def test_preference_validation_and_reset(self):
        with tempfile.TemporaryDirectory() as temp:
            kb = Knowledge(Path(temp) / 'test.sqlite')
            self.assertEqual(values(preferences(kb)), DEFAULTS)
            for key, valid in [('context_cap', '8192'), ('generation_cap', '128'), ('temperature_percent', '0')]:
                preferences(kb, key, valid)
                self.assertEqual(preferences(kb)[key], valid)
            for key, invalid in [('context_cap', '16385'), ('generation_cap', '129'), ('temperature_percent', '101'),
                                 ('temperature_percent', '-1'), ('temperature_percent', 'NaN'), ('context_cap', '٠')]:
                with self.assertRaises(ValueError):
                    preferences(kb, key, invalid)
            self.assertEqual(values(preferences(kb)), {'context_cap': 8192, 'generation_cap': 128, 'temperature_percent': 0})
            preferences(kb, 'private', 'on')
            clear_preferences(kb)
            self.assertEqual(values(preferences(kb)), DEFAULTS)
            self.assertEqual(preferences(kb)['private'], 'on')

    def test_caps_cannot_raise_profile_and_offline_stays_offline(self):
        self.assertEqual(effective((4096,350,'0'), {'context_cap':'16384','generation_cap':'1500'}), ((4096,350,'0'),0.2))
        self.assertEqual(effective((16384,1500,'3m'), {'context_cap':'8192','generation_cap':'128','temperature_percent':'50'}), ((8192,128,'3m'),0.5))
        self.assertEqual(effective((0,0,'0'), {'context_cap':'8192','generation_cap':'128'}), ((0,0,'0'),0.2))
        self.assertEqual(values({'context_cap':'bad','temperature_percent':True}), DEFAULTS)

    def test_request_options_and_original_provider(self):
        baseline = Ollama('fixture:7b','quality',cpu_threads=4,gpu_layers=8)
        configured = baseline.configured({'context_cap':'8192','generation_cap':'256','temperature_percent':'75'})
        self.assertEqual(baseline.performance, (12288,1000,'3m'))
        self.assertEqual(baseline.temperature, 0.2)
        class Opener:
            def open(inner,request,timeout):
                self.assertEqual(request.full_url,'http://127.0.0.1:11434/api/chat')
                payload=json.loads(request.data)
                self.assertEqual(payload['options'], {'use_mmap':False,'num_ctx':8192,'num_predict':256,'temperature':0.75,'num_thread':4,'num_gpu':8})
                self.assertEqual(payload['keep_alive'],'3m')
                return io.BytesIO(b'{"message":{"content":"fixture"}}')
        with patch('sc_copilot.core.urllib.request.build_opener',return_value=Opener()):
            self.assertEqual(configured.chat([{'role':'user','content':'question'}]),'fixture')

    def test_manual_adaptive_and_managed_caps(self):
        with tempfile.TemporaryDirectory() as temp:
            kb=Knowledge(Path(temp)/'test.sqlite')
            for key,value in [('ai_gpu','shared'),('performance','deep'),('context_cap','4096'),('generation_cap','128'),('temperature_percent','45')]:
                preferences(kb,key,value)
            seen=[]
            def chat(provider,messages):
                seen.append((provider.performance,provider.temperature,provider.options))
                return 'fixture'
            provider=Ollama(performance='deep')
            with patch.object(Ollama,'chat',chat):
                answer('Explain shield mechanics',kb,provider)
                preferences(kb,'adaptive','on');preferences(kb,'ai_gpu','shared')
                with patch('sc_copilot.core.available_memory_bytes',return_value=5*GIB),patch('sc_copilot.resources.system_cpu',return_value=0):
                    result=answer('Explain shield mechanics',kb,provider)
                    self.assertIn('deep → balanced',result)
                preferences(kb,'workload','gameplay')
                with patch('sc_copilot.model_policy.resolve',return_value=(('qwen2.5:7b','balanced',4,10),'fixture')):
                    result=answer('Explain shield mechanics',kb,provider)
                    self.assertIn('context 4096, generation cap 128',result)
            self.assertEqual(seen,[((4096,128,'3m'),0.45,{}),((4096,128,'1m'),0.45,{}),((4096,128,0),0.45,{'num_thread':4,'num_gpu':10})])
            self.assertEqual(provider.performance,(16384,1500,'3m'))

    def test_inventory_blocks_cloud_and_malformed_names(self):
        self.assertEqual(selectable_models(inventory=['z:1','A:7b','A:7b','m:cloud','http://host','bad model',None]),['A:7b','z:1'])
        with patch('sc_copilot.model_policy.installed',return_value={'qwen2.5:7b':1,'m:cloud':1}):
            self.assertEqual(selectable_models(),['qwen2.5:7b'])
