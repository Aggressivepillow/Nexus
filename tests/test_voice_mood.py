"""Voice moods: which delivery a line gets, the in-memory pitch and effort control for Kokoro, and warnings rendered ahead."""
import importlib.util
import io
import json
import os
import tempfile
import threading
import time
import unittest
import wave
import zipfile
from pathlib import Path
from unittest import mock

from sc_copilot import kokoro_mood,voice_clips
from sc_copilot.kokoro_voice import Speaker
from sc_copilot.speech_stream import SentenceStream
from sc_copilot.voice_mood import EXPRESSION,MOODS,READY,mood_for_warning,tone,words

HAS_NUMPY=all(importlib.util.find_spec(m) for m in ('misaki','num2words','numpy'))
VOICE_DEPS='n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI'


class MoodTests(unittest.TestCase):
    def test_urgent_is_higher_faster_and_louder_than_calm(self):
        calm,alert,urgent=(MOODS[k] for k in ('calm','alert','urgent'))
        for name in ('pitch','pace','energy','loud'):
            self.assertLess(getattr(calm,name),getattr(alert,name));self.assertLess(getattr(alert,name),getattr(urgent,name))

    def test_strength_goes_from_neutral_to_the_full_mood(self):
        self.assertEqual(tone('urgent',1.0),MOODS['urgent']);self.assertEqual(tone('urgent',0.0),MOODS['neutral'])
        self.assertAlmostEqual(tone('urgent',0.5).pitch,(1+MOODS['urgent'].pitch)/2)
        with self.assertRaises(ValueError):tone('furious')
        self.assertEqual([v for _,v in EXPRESSION.values()],[1.0,0.5,0.0])

    def test_words_never_change_only_the_full_stop(self):
        self.assertEqual(words('Get out of there.','urgent'),'Get out of there!')
        self.assertEqual(words('Get out of there.','calm'),'Get out of there.')
        self.assertEqual(words('Get out of there.','urgent',0),'Get out of there.')
        self.assertEqual(words('Wait...','urgent'),'Wait...')

    def test_flight_callouts(self):
        self.assertEqual(mood_for_warning('Pull up! Pull up!'),'urgent')
        self.assertEqual(mood_for_warning('Proximity warning. Something is close.'),'alert')

    def test_prepared_lines_are_the_sentences_that_get_spoken(self):
        from sc_copilot.combat_watch import HULL_STEPS,SHIELD_STEPS
        from sc_copilot.speech_stream import SentenceStream
        ready={line for line,_ in READY}
        for text in (HULL_STEPS[0][2].format(6),HULL_STEPS[0][2].format(25),SHIELD_STEPS[0][2],'Pull up! Pull up!','Collision warning!'):
            stream=SentenceStream('high')
            self.assertLessEqual(set(stream.feed(text)+stream.finish()),ready,text)


class ModelTests(unittest.TestCase):
    def curves(self):
        return b''.join(kokoro_mood._node('QLinearConv',('x',),c+'_quantized')+kokoro_mood._node('Squeeze',(c+'_quantized',),c+'_out') for c in kokoro_mood.CURVES)
    def test_only_the_producers_are_renamed(self):
        model=kokoro_mood._field(7,self.curves());out=kokoro_mood.steerable(model)
        self.assertEqual(sum(a!=b for a,b in zip(model,out)),2);self.assertGreater(len(out),len(model))
        for name in kokoro_mood.INPUTS:self.assertIn(name.encode(),out)
    def test_another_export_is_refused(self):
        self.assertIsNone(kokoro_mood.steerable(b'not a model'))
        self.assertIsNone(kokoro_mood.steerable(kokoro_mood._field(7,self.curves()*2)))


@unittest.skipUnless(HAS_NUMPY,VOICE_DEPS)
class EngineTests(unittest.TestCase):
    def test_finish_limits_peaks_and_keeps_length(self):
        import numpy as np
        from sc_copilot.voice_mood import finish
        x=(0.8*np.sin(np.arange(24000)/6)).astype(np.float32)
        loud=finish(x,MOODS['urgent']);self.assertEqual(len(loud),len(x));self.assertLess(float(abs(loud).max()),0.951)
        self.assertGreater(float(np.sqrt((loud**2).mean())),float(np.sqrt((x**2).mean())))
        self.assertTrue((finish(x,MOODS['neutral'])==x).all())

    def test_mood_borrows_phrasing_but_keeps_the_voice(self):
        import numpy as np
        from sc_copilot.kokoro_voice import KokoroEngine
        engine=KokoroEngine.__new__(KokoroEngine);engine.styles={'v':np.ones((510,1,256),np.float32)};engine.lean={'af_bella':np.zeros((510,1,256),np.float32)}
        style=engine.style_for('v',MOODS['urgent'],9)
        self.assertTrue((style[:,:128]==1).all());self.assertTrue((style[:,128:]==0.5).all());self.assertTrue((engine.styles['v']==1).all())

    def test_a_runtime_that_rejects_the_operators_still_speaks(self):
        from sc_copilot.kokoro_voice import KokoroEngine
        with tempfile.TemporaryDirectory() as folder:
            path=os.path.join(folder,'m.onnx')
            with open(path,'wb') as f:f.write(kokoro_mood._field(7,ModelTests().curves()))
            rt=mock.Mock();rt.InferenceSession.side_effect=[RuntimeError('no'),'plain']
            self.assertEqual(KokoroEngine.open_model(rt,path,None),('plain',False))


class Samples(list):
    def __mul__(self,factor):return Samples(x*factor for x in self)

class Engine:
    def __init__(self):self.calls=[]
    def synth(self,text,speed=1.0,voice=None,mood=None,strength=1.0):
        self.calls.append((text,mood,strength));return Samples([1.0]*100)

class Output:
    def __init__(self,device=None):pass
    def write(self,block):pass
    def close(self):pass


class RecordingTests(unittest.TestCase):
    def pack(self,folder,sentences):
        path=Path(folder)/'p.zip'
        with zipfile.ZipFile(path,'w') as z:
            index={}
            for i,sentence in enumerate(sentences):
                buffer=io.BytesIO()
                with wave.open(buffer,'wb') as w:
                    w.setnchannels(1);w.setsampwidth(2);w.setframerate(voice_clips.RATE);w.writeframes(b'\x00\x40'*100)
                index[sentence]=f'{i}.wav';z.writestr(f'{i}.wav',buffer.getvalue())
            z.writestr('index.json',json.dumps(index))
        return path

    def test_a_reply_is_recorded_only_when_every_sentence_is(self):
        with tempfile.TemporaryDirectory() as folder:
            path=self.pack(folder,['Hull 6 percent.','Get out of there.','Missile warning.'])
            self.assertEqual(voice_clips.plan(['Hull 6 percent.','Get out of there.'],path),['Hull 6 percent.','Get out of there.'])
            self.assertIsNone(voice_clips.plan(['Hull 6 percent.','Something new.'],path));self.assertIsNone(voice_clips.plan([],path))
            self.assertEqual(voice_clips.plan(['Missile warning.','5 flares reported.'],path),['Missile warning.'])
            self.assertIsNone(voice_clips.plan(['Missile warning.','Break left.'],path))

    @unittest.skipUnless(HAS_NUMPY,VOICE_DEPS)
    def test_load(self):
        with tempfile.TemporaryDirectory() as folder:
            path=self.pack(folder,['Break off.']);samples=voice_clips.load('Break off.',path)
            self.assertEqual(len(samples),100);self.assertAlmostEqual(float(samples[0]),0.5,places=3)
            self.assertIsNone(voice_clips.load('Other.',path));self.assertIsNone(voice_clips.load('Break off.',Path(folder)/'none.zip'))

    def test_only_the_nexus_voice_uses_them_and_the_setting_turns_them_off(self):
        s=Speaker(Engine,Output)
        with mock.patch.object(voice_clips,'plan',return_value=['x']):
            s.configure(voice='nexus_soft');self.assertEqual(s.recordings(['x']),['x'])
            s.configure(voice='wingman');self.assertIsNone(s.recordings(['x']))
            s.configure(voice='nexus_soft',clips=False);self.assertIsNone(s.recordings(['x']))

    def test_a_descent_warning_is_called_as_altitude(self):
        for message in ('Sink rate. 20 meters per second.','Sink rate, 20 meters a second at 90 meters.','Coming down fast, 20 meters a second, 90 meters up.'):
            self.assertEqual(voice_clips.altitude(message),voice_clips.ALTITUDE)
        self.assertEqual(voice_clips.altitude('Check gear.'),'Check gear.')
        stream=SentenceStream('high');self.assertEqual(stream.feed(voice_clips.ALTITUDE)+stream.finish(),[voice_clips.ALTITUDE])

    @unittest.skipUnless(HAS_NUMPY,VOICE_DEPS)
    def test_the_cockpit_pull_up_plays_with_every_voice(self):
        s=Speaker(Engine,Output)
        for text in voice_clips.COCKPIT:
            self.assertIsNotNone(voice_clips.load(text))
            for voice in ('nexus_soft','wingman'):
                s.configure(voice=voice);self.assertEqual(s.recordings([text]),[text])
            s.configure(voice='wingman',clips=False);self.assertIsNone(s.recordings([text]))

    @unittest.skipUnless(HAS_NUMPY,VOICE_DEPS)
    def test_silence_follows_the_last_sentence_so_its_end_is_not_held_back(self):
        import numpy as np
        done=threading.Event();written=[]
        class Keeps(Output):
            def write(self,block):written.append(block.copy())
        with mock.patch.object(voice_clips,'load',return_value=np.ones(1000,dtype=np.float32)):
            s=Speaker(Engine,Keeps,lambda kind,gen:kind=='finished' and done.set());s.configure()
            s.say('Break off.','urgent',True);self.assertTrue(done.wait(5))
        self.assertGreater(len(written),2);self.assertFalse(any(block.any() for block in written[1:]))
        self.assertGreaterEqual(sum(len(block) for block in written[1:]),9000)

    def test_a_recording_plays_without_loading_the_voice_model(self):
        done=threading.Event()
        def factory():raise AssertionError('model loaded')
        with mock.patch.object(voice_clips,'load',return_value=Samples([1.0]*10)):
            s=Speaker(factory,Output,lambda kind,gen:kind=='finished' and done.set());s.configure()
            s.say('Break off.','urgent',True);self.assertTrue(done.wait(5));self.assertIsNone(s.error)

    def test_jokes_and_lines_after_a_death_stay_in_the_everyday_voice(self):
        from sc_copilot.banter import INTROS,JOKES
        from sc_copilot.combat_watch import Life
        have=voice_clips._index(str(voice_clips.PACK))
        for text in (*JOKES,*INTROS.values(),*Life.DEAD,*Life.BACK,'Shields are holding. You can put more power into weapons.'):
            stream=SentenceStream('high')
            self.assertIsNone(voice_clips.plan(stream.feed(text)+stream.finish()),text)

    def test_every_warning_is_in_the_shipped_recordings(self):
        have=voice_clips._index(str(voice_clips.PACK))
        self.assertEqual(sorted(voice_clips.lines()),sorted(have))


class ReadyTests(unittest.TestCase):
    def until(self,condition):
        end=time.monotonic()+20
        while not condition() and time.monotonic()<end:time.sleep(0.02)
        self.assertTrue(condition())
    def test_warnings_are_rendered_while_quiet_and_played_without_a_new_render(self):
        engine=Engine();done=threading.Event()
        with mock.patch('sc_copilot.kokoro_voice.READY',(('Get out of there.','urgent'),)),mock.patch.object(voice_clips,'plan',return_value=None):
            s=Speaker(lambda:engine,Output,lambda kind,gen:kind=='finished' and done.set());s.configure();s.warm()
            self.until(lambda:('Get out of there.','urgent') in s.ready)
            s.say('Get out of there.','urgent');self.assertTrue(done.wait(5));self.assertEqual(len(engine.calls),1)
            done.clear();s.say('Get out of there.');self.assertTrue(done.wait(5));self.assertEqual(engine.calls[-1][1],'calm')
            s.configure(rate=3,expression='half');done.clear();s.say('Get out of there.','urgent');self.assertTrue(done.wait(5))
            self.assertEqual(engine.calls[-1],('Get out of there.','urgent',0.5))      # a changed setting never plays the old recording
    def test_unknown_values_are_refused(self):
        s=Speaker(Engine,Output)
        with self.assertRaises(ValueError):s.say('x','furious')
        with self.assertRaises(ValueError):s.configure(expression='loud')
    def test_saved_setting(self):
        from sc_copilot.settings import validate
        self.assertEqual(validate({})['voice_expression'],'full');self.assertEqual(validate({'voice_expression':'half'})['voice_expression'],'half')
        self.assertEqual(validate({'voice_expression':'loud'})['voice_expression'],'full')


if __name__=='__main__':unittest.main()
