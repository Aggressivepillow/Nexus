import unittest
from sc_copilot.model_policy import choose,GIB
from sc_copilot.resource_monitor import SessionMonitor

AI='luid_0x00000000_0x00000002'
GAME='luid_0x00000000_0x00000001'
PROFILE={'workload':'gameplay','performance':'balanced','gpu_adapter':AI,'gpu_bound':'on',
         'vram_total':'12','vram_reserve':'2','ram_reserve':'16'}
MODELS={'qwen2.5:3b':2*GIB,'qwen2.5:7b':5*GIB}

def adapters():
    return [{'adapter':GAME,'capacity_bytes':16*GIB,'dedicated_used_bytes':12*GIB,'busiest_engine_percent':99},
            {'adapter':AI,'capacity_bytes':12*GIB,'dedicated_used_bytes':GIB,'busiest_engine_percent':10}]

class DualGPUAdmissionTests(unittest.TestCase):
    def test_secondary_gpu_selected_despite_busy_game_gpu(self):
        choice,_=choose(PROFILE,48*GIB,adapters(),MODELS,20)
        self.assertEqual(choice,('qwen2.5:7b','balanced',4,-1))

    def test_invalid_or_missing_selected_gpu_metrics_rejected(self):
        for field,value in [('dedicated_used_bytes',-1),('dedicated_used_bytes',13*GIB),
                            ('capacity_bytes',0),('capacity_bytes',True),('busiest_engine_percent',None),
                            ('busiest_engine_percent',float('nan')),('busiest_engine_percent',101),
                            ('software',True)]:
            rows=adapters();rows[1][field]=value
            with self.subTest(field=field,value=value):
                self.assertIsNone(choose(PROFILE,48*GIB,rows,MODELS,20)[0])

    def test_bad_cpu_ram_and_inventory_samples_rejected(self):
        for cpu in (-1,101,float('nan'),True):
            self.assertIsNone(choose(PROFILE,48*GIB,adapters(),MODELS,cpu)[0])
        self.assertIsNone(choose(PROFILE,float('inf'),adapters(),MODELS,20)[0])
        self.assertIsNone(choose(PROFILE,48*GIB,adapters(),{'qwen2.5:3b':True},20)[0])

    def test_capacity_change_invalidates_cached_sample(self):
        monitor=SessionMonitor()
        monitor.add({'ram_bytes':48*GIB,'cpu_percent':20,'adapters':adapters()},PROFILE,now=10)
        self.assertIsNotNone(monitor.latest(PROFILE,now=11))
        self.assertIsNone(monitor.latest({**PROFILE,'vram_total':'16'},now=11))
