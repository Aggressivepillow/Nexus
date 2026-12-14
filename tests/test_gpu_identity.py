import unittest
from sc_copilot.gpu_identity import luid,correlate
from sc_copilot.model_diagnostics import allocation_delta,probe_allocation
from sc_copilot.model_policy import choose,GIB

A='luid_0x00000000_0x00000001'
B='luid_0x00000000_0x00000002'


class GPUIdentityTests(unittest.TestCase):
    def test_luid_and_exact_join(self):
        self.assertEqual(luid(-1,2),'luid_0xffffffff_0x00000002')
        rows=correlate([{'adapter':A,'name':'Gaming GPU'},{'adapter':B,'name':'Inference GPU'}],
                       [{'adapter':B,'dedicated_used_bytes':100,'busiest_engine_percent':12}])
        self.assertIsNone(rows[0]['dedicated_used_bytes'])
        self.assertEqual(rows[1]['dedicated_used_bytes'],100)
        self.assertEqual(rows[1]['name'],'Inference GPU')

    def test_capacity_upper_bound(self):
        p={'workload':'gameplay','performance':'balanced','gpu_adapter':B,'gpu_bound':'on',
           'vram_total':'16','vram_reserve':'2','ram_reserve':'16'}
        devices=[{'adapter':B,'capacity_bytes':6*GIB,'dedicated_used_bytes':GIB,'busiest_engine_percent':0}]
        models={'qwen2.5:3b':2*GIB,'qwen2.5:7b':5*GIB}
        self.assertIsNone(choose(p,48*GIB,devices,models)[0])
        devices[0]['capacity_bytes']=12*GIB
        self.assertEqual(choose(p,48*GIB,devices,models)[0][1],'balanced')
        devices[0]['dedicated_used_bytes']=None
        self.assertIsNone(choose(p,48*GIB,devices,models)[0])

    def test_allocation_delta_unknown_and_order(self):
        before=[{'adapter':A,'dedicated_used_bytes':10},{'adapter':B,'dedicated_used_bytes':None}]
        after=[{'adapter':B,'dedicated_used_bytes':80},{'adapter':A,'dedicated_used_bytes':13}]
        self.assertEqual([r['dedicated_delta_bytes'] for r in allocation_delta(before,after)],[None,3])

    def test_probe_idle_and_cleanup(self):
        calls=[]
        before=[{'adapter':A,'name':'Game','dedicated_used_bytes':10},
                {'adapter':B,'name':'AI','dedicated_used_bytes':20}]
        after=[{'adapter':A,'name':'Game','dedicated_used_bytes':10},
               {'adapter':B,'name':'AI','dedicated_used_bytes':200}]
        samples=iter([before,after])
        name='qwen2.5:3b'
        report=probe_allocation(name,inventory={name:2*GIB},running=[],snapshot=lambda:next(samples),
                                operation=lambda n,load:calls.append((n,load)),
                                observe=lambda:{'models':[{'name':name,'vram_bytes':180}]})
        self.assertEqual(calls,[(name,True),(name,False)])
        self.assertEqual([r['dedicated_delta_bytes'] for r in report['adapter_deltas']],[0,180])
        self.assertTrue(report['unload_acknowledged'])
        with self.assertRaises(ValueError):
            probe_allocation(name,inventory={name:2*GIB},running=[{'name':'busy'}],operation=lambda *_:self.fail('must not load'))

    def test_probe_cleanup_on_failed_observation(self):
        calls=[]
        name='qwen2.5:3b'
        def fail():raise OSError('fixture')
        with self.assertRaises(OSError):
            probe_allocation(name,inventory={name:2*GIB},running=[],
                             snapshot=lambda:[{'adapter':A,'dedicated_used_bytes':1}],
                             observe=fail,operation=lambda n,load:calls.append(load))
        self.assertEqual(calls,[True,False])
