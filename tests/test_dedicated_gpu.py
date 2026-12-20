"""AI on its own GPU (for example the game on an RX 9070 XT and Ollama pinned to an RX 6700 XT)."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge,Ollama,answer,DEDICATED_KEEP_ALIVE
from sc_copilot.intelligence import preferences
from sc_copilot.model_policy import choose,ram_reserve,GIB
from sc_copilot.resource_monitor import pressure
from sc_copilot import ai_setup

AI='luid_0x00000000_0x00000002';GAME='luid_0x00000000_0x00000001'
MODELS={'qwen2.5:3b':2*GIB,'qwen2.5:7b':5*GIB,'qwen2.5:14b':9*GIB}


def devices():
    # Game GPU full and busy; the 12 GB AI GPU idle.
    return [{'adapter':GAME,'dedicated_used_bytes':15*GIB,'capacity_bytes':16*GIB,'busiest_engine_percent':99},
            {'adapter':AI,'dedicated_used_bytes':GIB,'capacity_bytes':12*GIB,'busiest_engine_percent':5}]


def profile(**updates):
    # Baseline is the shared-GPU setup; tests opt in to 'dedicated' explicitly.
    return {'workload':'gameplay','performance':'balanced','gpu_adapter':AI,'gpu_bound':'on','vram_total':'12','vram_reserve':'1','ai_gpu':'shared',**updates}


class PolicyTests(unittest.TestCase):
    def test_ram_reserve(self):
        self.assertEqual(ram_reserve({'ai_gpu':'shared'}),16);self.assertEqual(ram_reserve({'ai_gpu':'dedicated'}),4)
        self.assertEqual(ram_reserve({}),4)   # no saved choice: AI on its own GPU by default
        self.assertEqual(ram_reserve({'ai_gpu':'dedicated','ram_reserve':'2'}),2)

    def test_game_using_most_ram_no_longer_blocks_7b_on_dedicated_gpu(self):
        # 10 GiB free system RAM while the game runs: below the 16 GiB default reserve.
        self.assertIsNone(choose(profile(),10*GIB,devices(),MODELS,40)[0])
        selected,reason=choose(profile(ai_gpu='dedicated'),10*GIB,devices(),MODELS,40)
        self.assertEqual(selected[:2],('qwen2.5:7b','balanced'));self.assertIn('dedicated GPU',reason)

    def test_gameplay_can_use_14b_on_its_own_gpu_when_vram_fits(self):
        p=profile(ai_gpu='dedicated',performance='quality')
        with patch('sc_copilot.model_estimates.estimate_memory',side_effect=lambda size,mode,prof,est:{'estimate_bytes':size+GIB}):
            self.assertEqual(choose(p,10*GIB,devices(),MODELS,97)[0][:2],('qwen2.5:14b','quality'))
            self.assertEqual(choose(profile(performance='quality'),48*GIB,devices(),MODELS,40)[0][:2],('qwen2.5:7b','balanced'))
            busy=[dict(d,dedicated_used_bytes=3*GIB) if d['adapter']==AI else d for d in devices()]
            self.assertEqual(choose(p,10*GIB,busy,MODELS,40)[0][:2],('qwen2.5:7b','balanced'))

    def test_still_needs_vram_and_a_ram_floor(self):
        full=[dict(d,dedicated_used_bytes=11*GIB) if d['adapter']==AI else d for d in devices()]
        self.assertIsNone(choose(profile(ai_gpu='dedicated'),10*GIB,full,MODELS,40)[0])
        self.assertIsNone(choose(profile(ai_gpu='dedicated'),3*GIB,devices(),MODELS,40)[0])

    def test_pressure_uses_smaller_reserve(self):
        sample={'ram_bytes':10*GIB,'cpu_percent':40,'adapters':devices()}
        self.assertEqual(pressure(sample,profile())[0],2)
        self.assertEqual(pressure(sample,profile(ai_gpu='dedicated'))[0],0)

    def test_on_by_default_until_turned_off(self):
        from sc_copilot.intelligence import ai_own_gpu
        self.assertTrue(ai_own_gpu({}));self.assertTrue(ai_own_gpu(None));self.assertTrue(ai_own_gpu({'ai_gpu':'dedicated'}))
        self.assertFalse(ai_own_gpu({'ai_gpu':'shared'}))
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            self.assertTrue(ai_own_gpu(preferences(kb)))
            preferences(kb,'ai_gpu','shared');self.assertFalse(ai_own_gpu(preferences(kb)))
            preferences(kb,'ai_gpu','');self.assertTrue(ai_own_gpu(preferences(kb)))

    def test_upgrade_resets_old_saved_off_once(self):
        from sc_copilot.intelligence import ai_own_gpu,apply_own_gpu_default
        from sc_copilot.settings import load,save
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite');preferences(kb,'ai_gpu','shared')
            apply_own_gpu_default(kb);self.assertTrue(ai_own_gpu(preferences(kb)))
            preferences(kb,'ai_gpu','dedicated');apply_own_gpu_default(kb);self.assertEqual(preferences(kb)['ai_gpu'],'dedicated')
            path=Path(d)/'s.json'
            self.assertFalse(load(path)['ai_gpu_default_applied'])
            save(path,dict(ai_gpu_default_applied=True));self.assertTrue(load(path)['ai_gpu_default_applied'])

    def test_preference_validation(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite');preferences(kb,'ai_gpu','dedicated')
            self.assertEqual(preferences(kb)['ai_gpu'],'dedicated')
            with self.assertRaises(ValueError):preferences(kb,'ai_gpu','both')


class AnswerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();p=Path(self.temp.name);self.kb=Knowledge(p/'kb.sqlite')
        (p/'d.json').write_text(json.dumps({'ships':[{'name':'Gladius','description':'fighter','version':'t'}]}));self.kb.ingest(p/'d.json')
    def tearDown(self):self.temp.cleanup()

    def sent(self,question='Explain Gladius shields'):
        seen=[]
        def chat(provider,messages):seen.append(provider.performance);return 'Gladius [1]'
        with patch.object(Ollama,'chat',chat):answer(question,self.kb,Ollama('qwen2.5:7b','balanced'))
        return seen[0]

    def test_keeps_model_loaded_on_dedicated_gpu(self):
        self.assertEqual(self.sent(),(8192,650,DEDICATED_KEEP_ALIVE))   # default: own GPU
        preferences(self.kb,'ai_gpu','shared')
        self.assertEqual(self.sent()[2],'1m')
        preferences(self.kb,'ai_gpu','dedicated')
        self.assertEqual(self.sent(),(8192,650,DEDICATED_KEEP_ALIVE))

    def test_adaptive_protection_does_not_downgrade_dedicated_gpu(self):
        preferences(self.kb,'adaptive','on');preferences(self.kb,'ai_gpu','shared')
        with patch('sc_copilot.core.available_memory_bytes',return_value=3*GIB),patch('sc_copilot.resources.system_cpu',return_value=97.0):
            self.assertEqual(self.sent()[0],4096)          # shared GPU: RAM/CPU guard drops to Light
            preferences(self.kb,'ai_gpu','dedicated')
            self.assertEqual(self.sent()[0],8192)          # own GPU: Balanced kept
        with patch('sc_copilot.core.available_memory_bytes',return_value=GIB):
            with patch.object(Ollama,'chat',side_effect=AssertionError('must not call')):
                self.assertIn('Offline search results',answer('Explain Gladius shields',self.kb,Ollama('qwen2.5:7b','balanced')))


class SetupTests(unittest.TestCase):
    def ready(self,model,dedicated):
        tags={'models':[{'name':model,'size':5*GIB}]}
        def fake(request,timeout=5):
            import io
            path=request.full_url.rsplit('11434',1)[1]
            body={'/api/version':{'version':'0.13.0'},'/api/tags':tags,'/api/show':{'capabilities':['completion']}}[path]
            class R(io.BytesIO):
                def __enter__(self):return self
                def __exit__(self,*a):return False
            return R(json.dumps(body).encode())
        return ai_setup.check(model,dedicated=dedicated,open_url=fake).report()

    def test_dedicated_guidance(self):
        self.assertNotIn('GGML_VK_VISIBLE_DEVICES',self.ready('qwen2.5:3b',False))
        text=self.ready('qwen2.5:3b',True)
        self.assertIn('GGML_VK_VISIBLE_DEVICES',text);self.assertIn('ollama ps',text);self.assertIn('qwen2.5:14b with Balanced fits',text)
        self.assertNotIn('qwen2.5:14b with Balanced',self.ready('qwen2.5:14b',True))


if __name__=='__main__':unittest.main()
