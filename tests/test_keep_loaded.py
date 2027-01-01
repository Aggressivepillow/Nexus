import json
import time
import unittest
from unittest.mock import Mock,patch
from sc_copilot import core
from sc_copilot.model_diagnostics import held,keep_loaded,lifecycle,resident


class Reply:
    def __enter__(self):return self
    def __exit__(self,*_):pass
    def read(self,_):return json.dumps({'done':True}).encode()


class KeepLoaded(unittest.TestCase):
    def setUp(self):
        self.addCleanup(core._HELD.clear);self.addCleanup(core._WARM.clear);core._HELD.clear();self.load=Mock()
        self.asker=core.Ollama('m:7b','balanced')

    def keep(self,later=0,profile=None):return keep_loaded('m:7b',profile or {},clock=lambda:time.monotonic()+later,load=self.load)

    def test_renewed_shortly_before_it_would_unload_with_the_same_context(self):
        self.asker._loaded(8192,'30m')
        self.assertFalse(self.keep(60));self.assertTrue(self.keep(1500));self.load.assert_called_once_with('m:7b',True,keep_alive='30m',num_ctx=8192)
        self.assertFalse(self.keep(1530));self.assertTrue(self.keep(3000))

    def test_never_when_not_wanted(self):
        self.assertFalse(self.keep())                                  # never loaded by Nexus
        self.asker._loaded(8192,'30m')
        for profile in ({'ai_gpu':'shared'},{'performance':'offline'}):self.assertFalse(self.keep(1500,profile))
        self.assertFalse(self.keep(1900))                              # already gone
        self.asker._loaded(8192,'3m');self.assertFalse(self.keep(100)) # shares the game's card
        self.asker.options['num_gpu']=20;self.asker._loaded(8192,'30m');self.assertFalse(self.keep(1500))
        self.load.assert_not_called()

    def test_unloading_by_hand_is_respected(self):
        self.asker._loaded(8192,'30m');self.assertTrue(held('m:7b'))
        lifecycle('m:7b',False,opener=Mock(open=lambda *_,**__:Reply()),inventory=('m:7b',));self.assertFalse(held('m:7b'));self.assertFalse(self.keep(1500))
        self.assertFalse(self.asker.is_warm())                         # so a remark does not load it again

    def test_asks_ollama_what_is_loaded(self):
        running=lambda *names:lambda:{'models':[{'name':n} for n in names]}
        self.assertTrue(resident('m:7b',running=running('x','m:7b')));self.assertTrue(resident('m',running=running('m:latest')))
        self.assertFalse(resident('m:7b',running=running('m:14b')));self.assertFalse(resident('m:7b',running=running()))

    def test_picking_an_action_does_not_shorten_its_stay(self):
        from sc_copilot.action_intent import model_pick
        from sc_copilot.official_telemetry import Action
        seen=[]
        def chat(provider,_):seen.append(provider.performance[2]);return '{"action": null}'
        with patch.object(core.Ollama,'chat',chat):
            for keep in (True,False):model_pick(self.asker,'turn on the glow',[Action('v_lights','Lights',False)],keep=keep)
        self.assertEqual(seen,['30m','1m'])


if __name__=='__main__':unittest.main()
