import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.inference_metrics import parse_metrics
from sc_copilot.model_policy import choose,resolve,GIB
from scripts.artifact_manifest import create,verify,NAME


class ResourceReleaseTests(unittest.TestCase):
    def test_resident_model_blocks_new_managed_allocation(self):
        with patch('sc_copilot.model_diagnostics.residency',return_value={'models':[{'name':'other model'}]}),patch('sc_copilot.model_policy.installed',side_effect=AssertionError('no admission')):
            result,reason=resolve({'workload':'gameplay'})
            self.assertIsNone(result)
            self.assertIn('resident models',reason)
        with patch('sc_copilot.model_diagnostics.residency',side_effect=OSError('unavailable')):
            self.assertIsNone(resolve({'workload':'gameplay'})[0])

    def test_partial_gpu_requires_full_estimated_headroom(self):
        adapter='luid_0x00000000_0x00000001'
        profile={'workload':'desktop','performance':'deep','hybrid':'on','gpu_layers':'10','gpu_adapter':adapter,'gpu_bound':'on','vram_total':'12','vram_reserve':'2'}
        devices=[{'adapter':adapter,'capacity_bytes':12*GIB,'dedicated_used_bytes':GIB,'busiest_engine_percent':10}]
        models={'qwen2.5:32b':20*GIB}
        self.assertIsNone(choose(profile,48*GIB,devices,models)[0])
        profile['gpu_layers']='0'
        self.assertEqual(choose(profile,48*GIB,devices,models)[0][1],'deep')

    def test_optional_metrics(self):
        result=parse_metrics({'total_duration':2_000_000_000,'load_duration':500_000_000,
                              'prompt_eval_duration':200_000_000,'prompt_eval_count':100,
                              'eval_duration':1_000_000_000,'eval_count':25})
        self.assertEqual(result['total_duration_ms'],2000)
        self.assertEqual(result['generated_tokens_per_second'],25)
        self.assertEqual(result['prompt_tokens_per_second'],500)
        self.assertEqual(parse_metrics({'eval_count':True,'eval_duration':-1,'total_duration':'2'}),{})
        self.assertNotIn('generated_tokens_per_second',parse_metrics({'eval_count':25,'eval_duration':0}))

    def test_duplicate_manifest_keys_fail(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'data.bin').write_bytes(b'fixture')
            self.assertEqual(create(root),1);self.assertEqual(verify(root),1)
            p=root/NAME;raw=p.read_text(encoding='utf-8')
            p.write_text(raw.replace('"format":', '"format":"sc-copilot-artifact-v1","format":',1),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Duplicate'):verify(root)

    def test_manifest_walk_error_not_silently_ignored(self):
        def denied(*args,**kwargs):
            kwargs['onerror'](PermissionError('fixture'))
            return iter(())
        with tempfile.TemporaryDirectory() as d,patch('scripts.artifact_manifest.os.walk',side_effect=denied):
            with self.assertRaises(PermissionError):create(d)
            self.assertFalse((Path(d)/NAME).exists())
