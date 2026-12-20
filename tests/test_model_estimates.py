import unittest
from unittest.mock import patch

from sc_copilot.model_estimates import estimate_memory, fit_report, review, GIB
from sc_copilot.model_policy import choose, choose_sample

AI = 'luid_0x00000000_0x00000002'
GAME = 'luid_0x00000000_0x00000001'
PROFILE = {'ai_gpu':'shared','workload':'desktop','performance':'deep','gpu_adapter':AI,'gpu_bound':'on',
           'vram_total':'16','vram_reserve':'2','ram_reserve':'16','cpu_threads':'8'}
MODELS = {'qwen2.5:3b':2*GIB,'qwen2.5:7b':5*GIB,'qwen2.5:14b':10*GIB}
SAMPLE = {'ram_bytes':48*GIB,'cpu_percent':20,'adapters':[
    {'adapter':GAME,'capacity_bytes':16*GIB,'dedicated_used_bytes':12*GIB,'busiest_engine_percent':99},
    {'adapter':AI,'capacity_bytes':16*GIB,'dedicated_used_bytes':2*GIB,'busiest_engine_percent':10}]}


class ModelEstimateTests(unittest.TestCase):
    def test_context_and_installed_size_keep_old_floor(self):
        self.assertEqual(estimate_memory(10*GIB,'quality',{},12)['estimate_bytes'],13*GIB)
        limited = estimate_memory(10*GIB,'quality',{'context_cap':'4096'},12)
        self.assertEqual(limited['estimate_bytes'],12*GIB)
        self.assertEqual(limited['context'],4096)
        self.assertEqual(estimate_memory(GIB,'deep',{},24)['estimate_bytes'],24*GIB)
        self.assertEqual(estimate_memory(6*GIB,'balanced',{},7)['estimate_bytes'],8*GIB)
        for bad in (True,-1,0,2**45):
            with self.assertRaises(ValueError):estimate_memory(bad,'light',{})

    def test_admission_uses_exact_same_estimate(self):
        self.assertEqual(choose(PROFILE,48*GIB,SAMPLE['adapters'],MODELS,20)[0][1],'balanced')
        limited = {**PROFILE,'context_cap':'4096'}
        self.assertEqual(choose(limited,48*GIB,SAMPLE['adapters'],MODELS,20)[0][1],'quality')
        self.assertEqual(choose_sample({**limited,'workload':'gameplay'},SAMPLE,MODELS)[0][1],'balanced')

    def test_report_limits_and_critical_pressure(self):
        report=fit_report(PROFILE,'qwen2.5:14b',SAMPLE,MODELS,[])
        self.assertIn('estimated 13.00 GiB',report)
        self.assertIn('Gameplay: qwen2.5:7b / balanced',report)
        self.assertIn('Desktop: qwen2.5:7b / balanced',report)
        self.assertIn('qwen2.5:32b / deep: not installed',report)
        self.assertIn('GPU below estimate',report)
        report=fit_report({**PROFILE,'context_cap':'4096'},'qwen2.5:14b',SAMPLE,MODELS,[])
        self.assertIn('Desktop: qwen2.5:14b / quality',report)
        self.assertIn('4,096 context tokens',report)
        report=fit_report(PROFILE,'qwen2.5:14b',{**SAMPLE,'cpu_percent':99},MODELS,[])
        self.assertIn('Gameplay: offline — critical gameplay resource pressure',report)

    def test_residency_and_manual_only_model(self):
        inventory={**MODELS,'custom:local':3*GIB}
        report=fit_report(PROFILE,'custom:local',SAMPLE,inventory,[{'name':'custom:local'}])
        self.assertIn('custom:local: file',report)
        self.assertEqual(report.count('Ollama already has resident models'),2)
        report=fit_report(PROFILE,'custom:local',SAMPLE,{'custom:local':3*GIB},[])
        self.assertIn('Gameplay: offline',report)
        self.assertIn('Desktop: offline',report)
        self.assertIn('Invalid or cloud-labelled model name',fit_report(PROFILE,'model:cloud',SAMPLE,inventory,[]))

    def test_unknown_or_unconfirmed_gpu_and_cpu_only(self):
        report=fit_report({**PROFILE,'gpu_bound':'off'},'qwen2.5:7b',SAMPLE,MODELS,[])
        self.assertIn('Gameplay: offline',report)
        self.assertIn('Desktop: offline',report)
        report=fit_report({**PROFILE,'gpu_bound':'off','hybrid':'on','gpu_layers':'0'},'qwen2.5:7b',SAMPLE,MODELS,[])
        self.assertIn('Gameplay: offline',report)
        self.assertIn('Desktop: qwen2.5:14b / quality',report)
        self.assertIn('GPU layers 0',report)

    def test_review_is_read_only(self):
        with patch('sc_copilot.model_policy.installed',return_value=MODELS) as tags, \
             patch('sc_copilot.model_diagnostics.residency',return_value={'models':[]}) as ps, \
             patch('sc_copilot.resource_monitor.collect',return_value=SAMPLE) as hardware, \
             patch('sc_copilot.core.Ollama.chat',side_effect=AssertionError('No inference')), \
             patch('sc_copilot.model_diagnostics.lifecycle',side_effect=AssertionError('No lifecycle action')):
            self.assertIn('Gameplay: qwen2.5:7b',review(PROFILE,'qwen2.5:7b'))
            tags.assert_called_once_with();ps.assert_called_once_with();hardware.assert_called_once_with()
