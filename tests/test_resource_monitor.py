import unittest
from unittest.mock import patch
from sc_copilot.resource_monitor import pressure,SessionMonitor,GIB
from sc_copilot.model_policy import resolve

AI='luid_0x00000000_0x00000002'
GAME='luid_0x00000000_0x00000001'
PROFILE={'ai_gpu':'shared','workload':'gameplay','performance':'balanced','gpu_adapter':AI,'gpu_bound':'on',
         'vram_total':'12','vram_reserve':'2','ram_reserve':'16'}
MODELS={'qwen2.5:3b':2*GIB,'qwen2.5:7b':5*GIB}


def sample(ram=48*GIB,cpu=20,ai_used=GIB,game_used=10*GIB):
    return {'ram_bytes':ram,'cpu_percent':cpu,'app_rss_bytes':100,'sample_seconds':.4,
            'adapters':[{'adapter':AI,'capacity_bytes':12*GIB,'dedicated_used_bytes':ai_used,'busiest_engine_percent':15},
                        {'adapter':GAME,'capacity_bytes':16*GIB,'dedicated_used_bytes':game_used,'busiest_engine_percent':99}]}


class ResourceMonitorTests(unittest.TestCase):
    def test_busy_game_gpu_not_alone_pressure(self):
        self.assertEqual(pressure(sample(),PROFILE)[0],0)
        self.assertEqual(pressure(sample(game_used=16*GIB),PROFILE)[0],1)
        self.assertEqual(pressure(sample(ai_used=11*GIB),PROFILE)[0],2)
        self.assertEqual(pressure(sample(cpu=98),PROFILE)[0],2)

    def test_immediate_downgrade_slow_recovery(self):
        monitor=SessionMonitor()
        self.assertEqual(monitor.add(sample(ram=12*GIB),PROFILE,now=1)['level'],2)
        self.assertEqual(monitor.add(sample(),PROFILE,now=2)['level'],2)
        self.assertEqual(monitor.add(sample(ram=None),PROFILE,now=3)['level'],2)
        self.assertEqual(monitor.add(sample(),PROFILE,now=4)['level'],2)
        self.assertEqual(monitor.add(sample(),PROFILE,now=5)['level'],1)
        self.assertEqual(monitor.add(sample(),PROFILE,now=6)['level'],1)
        self.assertEqual(monitor.add(sample(),PROFILE,now=7)['level'],0)

    def test_bounded_summary_and_stale_cache(self):
        monitor=SessionMonitor(limit=2)
        for i in range(3):monitor.add(sample(cpu=10+i),PROFILE,now=i)
        self.assertEqual(monitor.summary()['samples'],2)
        self.assertEqual(monitor.summary()['max_cpu_percent'],12)
        self.assertIsNotNone(monitor.latest(PROFILE,now=10))
        self.assertIsNone(monitor.latest(PROFILE,now=30))
        self.assertIsNone(monitor.latest({**PROFILE,'gpu_adapter':GAME},now=10))
        monitor.clear()
        self.assertEqual(monitor.summary()['samples'],0)

    def test_managed_inference_uses_fresh_pressure(self):
        monitor=SessionMonitor()
        monitor.add(sample(cpu=92),PROFILE)
        with patch('sc_copilot.model_policy.installed',return_value=MODELS),patch('sc_copilot.model_diagnostics.residency',return_value={'models':[]}),patch('sc_copilot.resource_monitor.collect',side_effect=AssertionError('fresh sample should be reused')):
            choice,_=resolve(PROFILE,monitor)
            self.assertEqual(choice[1],'light')
            monitor.add(sample(cpu=99),PROFILE)
            choice,reason=resolve(PROFILE,monitor)
            self.assertIsNone(choice)
            self.assertIn('critical',reason)

    def test_unmonitored_gameplay_respects_critical_pressure(self):
        rows=[{**gpu,'software':False} for gpu in sample()['adapters']]
        with patch('sc_copilot.model_diagnostics.residency',return_value={'models':[]}), patch('sc_copilot.gpu_identity.report',return_value={'adapters':rows}), patch('sc_copilot.core.available_memory_bytes',return_value=48*GIB), patch('sc_copilot.resources.system_cpu',return_value=99), patch('sc_copilot.model_policy.installed',side_effect=AssertionError('critical pressure must skip model inventory')):
            choice,reason=resolve(PROFILE)
            self.assertIsNone(choice)
            self.assertIn('critical',reason)

    def test_unmonitored_gameplay_distinguishes_busy_and_saturated_game_gpu(self):
        rows=[{**gpu,'software':False} for gpu in sample()['adapters']]
        with patch('sc_copilot.model_diagnostics.residency',return_value={'models':[]}), patch('sc_copilot.gpu_identity.report',return_value={'adapters':rows}), patch('sc_copilot.core.available_memory_bytes',return_value=48*GIB), patch('sc_copilot.resources.system_cpu',return_value=20), patch('sc_copilot.model_policy.installed',return_value=MODELS):
            self.assertEqual(resolve(PROFILE)[0][1],'balanced')
            rows[1]['dedicated_used_bytes']=16*GIB
            self.assertEqual(resolve(PROFILE)[0][1],'light')
