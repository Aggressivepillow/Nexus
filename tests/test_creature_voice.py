"""Splicer, the one male voice: its sound, and what happens to saved choices of the male voices that went."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sc_copilot import creature_voice as cv
from sc_copilot.kokoro_voice import BLENDS,CREATURES,MALE,RETIRED,VOICES,current,parts
from sc_copilot.voice_mood import MOODS

HAS_NUMPY=importlib.util.find_spec('numpy') is not None
VOICE_DEPS='n/a on this platform: needs numpy (voice dependencies)'


class OneMaleVoice(unittest.TestCase):
    def test_splicer_is_the_only_male_voice(self):
        male=[v for v in VOICES if sum(w for p,w in parts(v) if p[1]=='m')>0.5]
        self.assertEqual(male,[MALE]);self.assertFalse(RETIRED&set(VOICES));self.assertFalse(RETIRED&set(BLENDS));self.assertEqual(set(CREATURES),{MALE})

    def test_saved_choices_move_to_it(self):
        from sc_copilot.settings import DEFAULTS,validate
        for old in RETIRED:
            self.assertEqual(current(old),MALE);self.assertEqual(validate({'kokoro_voice':old,'kokoro_emma_applied':True,'kokoro_signature_applied':True})['kokoro_voice'],MALE)
            self.assertEqual(validate({'controller_voice':old})['controller_voice'],DEFAULTS['controller_voice'])
        self.assertEqual(current('rook'),'rook');self.assertIsNone(current(None));self.assertEqual(current('nope'),'nope')

    def test_a_saved_crew_member_is_kept(self):
        from sc_copilot import crew_members as crew
        from sc_copilot.core import Knowledge
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite');crew.save(kb,crew.Member('Dax','gunner','rook'))
            with kb.connect() as db:db.execute("UPDATE crew_members SET voice='am_puck'")
            self.assertEqual([(m.name,m.voice) for m in crew.load(kb)],[('Dax',MALE)])
            with kb.connect() as db:self.assertEqual(db.execute('SELECT voice FROM crew_members').fetchone()[0],'am_puck')      # comes back with the voice

    def test_delivery_is_lower_and_a_warning_keeps_its_pace(self):
        said=lambda mood:(lambda c,share:(cv.delivery(MOODS[mood],c),c,share))(*cv.in_mood(cv.SPLICER,mood))
        calm,c,share=said('calm');self.assertLess(calm.pitch,MOODS['calm'].pitch);self.assertEqual(calm.lean,());self.assertEqual(share,1);self.assertLess(calm.pace*c.drop,MOODS['calm'].pace)
        for mood in ('alert','urgent'):
            warning,c,share=said(mood);self.assertAlmostEqual(warning.pace*c.drop,MOODS[mood].pace);self.assertGreater(c.drop,cv.SPLICER.drop);self.assertEqual(share,cv.PLAIN_WARNING)


@unittest.skipUnless(HAS_NUMPY,VOICE_DEPS)
class SoundTests(unittest.TestCase):
    def voice(self,hz=120,seconds=1.0):
        import numpy as np
        t=np.arange(int(24000*seconds))/24000
        return (0.4*sum(np.sin(2*np.pi*hz*k*t)/k for k in range(1,12))/2).astype(np.float32)

    def test_lower_rougher_same_loudness_and_repeatable(self):
        import numpy as np
        x=self.voice();y=cv.apply(x,seed=3);c=cv.SPLICER
        self.assertEqual(y.dtype,np.float32);self.assertAlmostEqual(len(y)/len(x),1/c.drop,places=2)
        self.assertAlmostEqual(float(np.abs(y).max()),float(np.abs(x).max()),places=3);self.assertTrue(np.isfinite(y).all())
        self.assertTrue(np.array_equal(y,cv.apply(x,seed=3)))
        track=cv.pitch_track(x.astype(float),24000,240);self.assertAlmostEqual(float(np.median(track[track>0])),120,delta=3)
        power=lambda s,hz:np.abs(np.fft.rfft(s))[int(hz*len(s)/24000)-6:int(hz*len(s)/24000)+7].max()/len(s)
        half=120*c.drop*1.5      # between the first two harmonics: only the half-pitch growl puts sound there
        self.assertGreater(power(y,half),5*power(cv.resample(x.astype(float),c.drop),half));self.assertGreater(power(y,half),power(cv.apply(x,share=cv.PLAIN_WARNING,seed=3),half))

    def test_silence_and_scraps(self):
        import numpy as np
        for n in (0,1,50,900,3000):
            self.assertEqual(float(np.abs(cv.apply(np.zeros(n,dtype=np.float32))).sum()),0);self.assertTrue(np.isfinite(cv.apply(np.full(n,0.1,dtype=np.float32))).all())

    def test_only_splicer_gets_it(self):
        import numpy as np
        from sc_copilot.kokoro_voice import KokoroEngine
        engine=KokoroEngine.__new__(KokoroEngine);engine.np=np;engine.voice='rook';engine.input='tokens';engine.lean={}
        engine.styles={v:np.zeros((510,1,256),dtype=np.float32) for v in (MALE,'rook')};engine.g2p=SimpleNamespace(phonemize=lambda text:'ɡˈO')
        made=self.voice();engine.session=SimpleNamespace(run=lambda _,feed:[made])
        self.assertEqual(len(engine.synth('Go.',voice='rook')),len(made));self.assertGreater(len(engine.synth('Go.',voice=MALE)),len(made))


if __name__=='__main__':unittest.main()
