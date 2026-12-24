"""Ship comms effect: band-limiting, level, determinism, squelch bursts, and the Speaker wiring."""
import importlib.util
import os
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

HAS_NUMPY=importlib.util.find_spec('numpy') is not None


@unittest.skipUnless(HAS_NUMPY,'n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI')
class EffectTests(unittest.TestCase):
    def tone_mix(self,rate=24000):
        import numpy as np
        t=np.arange(rate)/rate
        return (0.3*np.sin(2*np.pi*80*t)+0.3*np.sin(2*np.pi*1000*t)+0.3*np.sin(2*np.pi*9000*t)).astype(np.float32)

    def level(self,x,freq,rate=24000):
        import numpy as np
        spectrum=np.abs(np.fft.rfft(x));f=np.fft.rfftfreq(len(x),1/rate)
        return spectrum[np.argmin(abs(f-freq))]

    def test_off_and_unknown_return_input(self):
        from sc_copilot.voice_fx import apply
        x=self.tone_mix()
        self.assertIs(apply(x,'off'),x);self.assertIs(apply(x,'nonsense'),x);self.assertEqual(len(apply(x[:0],'ship')),0)

    def test_presets_cut_lows_and_highs_and_keep_mids(self):
        from sc_copilot.voice_fx import apply,PRESETS
        x=self.tone_mix()
        for effect in PRESETS:
            y=apply(x,effect)
            self.assertEqual(len(y),len(x));self.assertEqual(str(y.dtype),'float32')
            ratio=lambda f:self.level(y,f)/self.level(x,f)
            self.assertGreater(ratio(1000),2*ratio(80),effect)
            if effect!='helmet':self.assertGreater(ratio(1000),4*ratio(9000),effect)
        self.assertLess(self.level(apply(x,'radio'),9000),self.level(apply(x,'helmet'),9000))

    def test_level_is_capped_and_deterministic(self):
        import numpy as np
        from sc_copilot.voice_fx import apply,PEAK
        x=self.tone_mix()
        for effect in ('helmet','ship','radio'):
            y=apply(x,effect,seed=5)
            self.assertLessEqual(float(np.max(np.abs(y))),PEAK+1e-6)
            self.assertTrue(np.array_equal(y,apply(x,effect,seed=5)))
        quiet=apply(x*0.1,'ship');self.assertLessEqual(float(np.max(np.abs(quiet))),float(np.max(np.abs(x*0.1)))+1e-6)

    def test_squelch_only_for_comms_presets(self):
        from sc_copilot.voice_fx import squelch
        self.assertEqual(len(squelch('off')),0);self.assertEqual(len(squelch('helmet')),0)
        for effect in ('ship','radio'):
            opening,closing=squelch(effect),squelch(effect,closing=True)
            self.assertTrue(0<len(opening)<24000*0.2 and 0<len(closing)<24000*0.2)
            self.assertLessEqual(float(abs(opening).max()),1.0)

    def test_settings_validate_effect(self):
        from sc_copilot.settings import validate
        self.assertEqual(validate({})['comms_effect'],'off')
        for effect in ('ship','radio'):
            old=validate({'comms_effect':effect});self.assertEqual(old['comms_effect'],'off')             # saved before 0.9.7: off once
            self.assertEqual(validate({**old,'comms_effect':effect})['comms_effect'],effect)              # chosen afterwards: kept
        self.assertEqual(validate({'comms_effect':'loud','comms_off_applied':True})['comms_effect'],'off')


class FakeEngine:
    def synth(self,text,speed=1.0,voice=None,mood=None,strength=1.0):
        import numpy as np
        return (0.2*np.sin(np.arange(4800)/4)).astype(np.float32)


class FakeOutput:
    instances=[]
    def __init__(self,device=None):self.blocks=[];FakeOutput.instances.append(self)
    def write(self,block):self.blocks.append(block.copy())
    def close(self):pass


PAUSE=7200      # samples: the calm 0.3 s between "One." and "Two." (voice_mood.PAUSES)


@unittest.skipUnless(HAS_NUMPY,'n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI')
@patch('sc_copilot.kokoro_voice.TAIL',0)      # the closing silence has its own test (test_voice_mood)
class SpeakerEffectTests(unittest.TestCase):
    def run_reply(self,effect):
        from sc_copilot.kokoro_voice import Speaker
        FakeOutput.instances.clear();done=threading.Event();events=[]
        def on_event(kind,gen):
            events.append(kind)
            if kind=='finished':done.set()
        s=Speaker(lambda:FakeEngine(),FakeOutput,on_event);s.configure(effect=effect,volume=100)
        s.say('One.');s.say('Two.');queued=s.close_reply()
        self.assertTrue(done.wait(5))
        time.sleep(0.05)
        return queued,sum(len(b) for b in FakeOutput.instances[0].blocks),events

    def test_comms_adds_open_and_close_bursts(self):
        from sc_copilot.voice_fx import squelch
        queued,total,events=self.run_reply('ship')
        self.assertTrue(queued);self.assertEqual(events.count('finished'),1)
        self.assertEqual(total,9600+PAUSE+len(squelch('ship'))+len(squelch('ship',closing=True)))

    def test_off_is_unchanged(self):
        queued,total,events=self.run_reply('off')
        self.assertFalse(queued);self.assertEqual(total,9600+PAUSE)

    def test_unknown_effect_rejected(self):
        from sc_copilot.kokoro_voice import Speaker
        with self.assertRaises(ValueError):Speaker(lambda:FakeEngine(),FakeOutput).configure(effect='loud')


if __name__=='__main__':unittest.main()
