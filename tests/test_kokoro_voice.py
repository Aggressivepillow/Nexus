"""Kokoro speaker queue: overlap of synthesis and playback, stop, failure (fake engine and audio device)."""
import importlib.util
import os
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from sc_copilot.kokoro_voice import Speaker, KokoroEngine, opening, speed_for, VOICES, DEFAULT_VOICE


class Samples(list):
    """Stands in for a numpy float32 array (scaling, slicing, len) so the test needs no numpy."""
    def __mul__(self,factor):return Samples(x*factor for x in self)


class FakeEngine:
    def __init__(self,delay=0.0,fail_on=None):
        self.delay=delay;self.fail_on=fail_on;self.texts=[]
    def synth(self,text,speed=1.0,voice=None,mood=None,strength=1.0):
        self.voice=voice
        if text==self.fail_on:raise RuntimeError('boom')
        time.sleep(self.delay);self.texts.append(text)
        return Samples([1.0]*4800)


class FakeOutput:
    instances=[]
    def __init__(self,device=None):
        self.device=device;self.blocks=[];self.closed=False;FakeOutput.instances.append(self)
    def write(self,block):self.blocks.append(block.copy());time.sleep(0.005)
    def close(self):self.closed=True


class Events:
    def __init__(self):self.items=[];self.cond=threading.Condition()
    def __call__(self,kind,gen):
        with self.cond:self.items.append((kind,gen));self.cond.notify_all()
    def wait(self,kind,timeout=5):
        end=time.monotonic()+timeout
        with self.cond:
            while not any(k==kind for k,_ in self.items):
                left=end-time.monotonic()
                if left<=0:return False
                self.cond.wait(left)
        return True


class SpeakerTests(unittest.TestCase):
    def setUp(self):FakeOutput.instances.clear()
    @patch('sc_copilot.kokoro_voice.TAIL',0)      # the closing silence has its own test (test_voice_mood)
    def test_sentences_play_in_order_with_volume(self):
        engine=FakeEngine();events=Events()
        s=Speaker(lambda:engine,FakeOutput,events);s.configure(rate=0,volume=50,device=3,voice='bm_george')
        gen=s.say('One.');s.say('Two.')
        self.assertTrue(events.wait('finished'))
        self.assertEqual(engine.texts,['One.','Two.']);self.assertEqual(engine.voice,'bm_george');self.assertEqual(events.items[0],('started',gen))
        out=FakeOutput.instances[0];self.assertEqual(out.device,3)
        self.assertAlmostEqual(out.blocks[0][0],0.5);self.assertEqual(sum(len(b) for b in out.blocks),9600+7200)   # 0.3 s of silence between the two
        self.assertFalse(s.active())

    def test_a_replaced_player_ends_its_threads_and_drops_the_model(self):
        events=Events();s=Speaker(FakeEngine,FakeOutput,events);s.say('One.');self.assertTrue(events.wait('finished'))
        s.close()
        for thread in s.threads:thread.join(3);self.assertFalse(thread.is_alive())
        self.assertIsNone(s.engine);self.assertTrue(FakeOutput.instances[-1].closed)

    def test_a_lost_sound_device_is_told_apart_from_a_broken_voice(self):
        class Gone(FakeOutput):
            def write(self,block):raise OSError('unplugged')
        for output,engine,lost in ((Gone,FakeEngine(),True),(FakeOutput,FakeEngine(fail_on='One.'),False)):
            events=Events();s=Speaker(lambda:engine,output,events);s.say('One.');self.assertTrue(events.wait('failed'));self.assertEqual(s.device_lost,lost)

    def test_audio_device_opens_while_the_voice_is_made_and_stays_open_between_sentences(self):
        engine=FakeEngine(delay=0.7);events=Events();s=Speaker(lambda:engine,FakeOutput,events)
        s.say('One.');s.say('Two.');time.sleep(0.3)
        self.assertEqual(engine.texts,[]);self.assertEqual(len(FakeOutput.instances),1);self.assertEqual(events.items,[])
        self.assertTrue(events.wait('finished'));self.assertEqual(len(FakeOutput.instances),1)
        time.sleep(0.8);self.assertTrue(FakeOutput.instances[0].closed)

    def test_a_long_first_sentence_starts_with_its_first_part(self):
        long='Refuel stops around Crusader: Seraphim Station, Port Olisar, and the rest stop at the first Lagrange point.'
        cut=['Refuel stops around Crusader:','Seraphim Station, Port Olisar, and the rest stop at the first Lagrange point.']
        self.assertEqual(opening(long),cut)
        for whole in ('Fuel is at 82 percent, enough for one jump.','Shields are at 1,200 of 4,800 and the generator is still running as it should',
                      'Yes, the Gladius is a light fighter with one seat and no room for any cargo at all.',
                      'The closest stop (Port Olisar, near Crusader) has fuel and repairs for every small ship.',
                      'It is called the Sabre, '+'and it is a stealth fighter '*5):self.assertEqual(opening(whole),[whole])
        def spoken(mood='calm',own='',voice=None):
            engine=FakeEngine();events=Events();s=Speaker(lambda:engine,FakeOutput,events)
            with patch.object(s,'_own',return_value=own),patch.object(s,'_say_own',side_effect=lambda gen,text,*_:engine.texts.append(text) or False):
                s.say(long,mood,voice=voice);s.say(long,mood,voice=voice);self.assertTrue(events.wait('finished'))
                time.sleep(0.05);self.assertEqual([k for k,_ in events.items],['started','finished']);self.assertFalse(s.active())
            return engine.texts
        self.assertEqual(spoken(),[*cut,long]);self.assertEqual(spoken('urgent'),[long,long])
        self.assertEqual(spoken(own='mine',voice='bm_george'),[*cut,long]);self.assertNotIn(cut[0],spoken(own='mine'))

    def test_stop_drops_queue(self):
        engine=FakeEngine(delay=0.05);events=Events()
        s=Speaker(lambda:engine,FakeOutput,events)
        for i in range(5):s.say(f'Sentence {i}.')
        time.sleep(0.02);s.stop();time.sleep(0.3)
        self.assertLessEqual(len(engine.texts),2);self.assertFalse(s.active())
        self.assertFalse(any(k=='finished' for k,_ in events.items))

    def test_engine_failure_reports_type_only(self):
        events=Events();s=Speaker(lambda:FakeEngine(fail_on='Bad.'),FakeOutput,events)
        s.say('Bad.')
        self.assertTrue(events.wait('failed'));self.assertEqual(s.error,'RuntimeError')

    def test_load_failure_retries_on_next_say(self):
        calls=[];events=Events()
        def factory():
            calls.append(1)
            if len(calls)==1:raise ValueError('missing files')
            return FakeEngine()
        s=Speaker(factory,FakeOutput,events);s.warm();time.sleep(0.1)
        s.say('Hello there.');self.assertTrue(events.wait('finished'));self.assertEqual(len(calls),2)

    def test_settings(self):
        self.assertEqual(speed_for(0),1.0);self.assertEqual(speed_for(10),1.5);self.assertEqual(speed_for(-10),0.5)
        self.assertIn(DEFAULT_VOICE,VOICES)
        with self.assertRaises(ValueError):Speaker(lambda:FakeEngine(),FakeOutput).configure(volume=101)
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):KokoroEngine(folder)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class PlaybackTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtCore import QCoreApplication
        self.app=QCoreApplication.instance() or QCoreApplication([])
    def pump(self,until,timeout=5):
        end=time.monotonic()+timeout
        while not until() and time.monotonic()<end:self.app.processEvents();time.sleep(0.01)
    def test_reply_completes_only_after_text_ends(self):
        from sc_copilot.kokoro_qt import KokoroPlayback
        done=[];started=[]
        holder={}
        speaker=Speaker(lambda:FakeEngine(),FakeOutput,lambda kind,gen:holder['p']._event.emit(kind,gen))
        p=KokoroPlayback('unused','af_heart',speaker=speaker);holder['p']=p
        p.completed.connect(done.append);p.started.connect(lambda:started.append(1))
        p.begin();p.add('First sentence.')
        self.pump(lambda:speaker.pending==0);self.app.processEvents()
        self.assertEqual(done,[]);self.assertTrue(p.active);self.assertEqual(started,[1])   # model still writing
        p.add('Second sentence.');p.end()
        self.pump(lambda:done)
        self.assertEqual(done,[True]);self.assertFalse(p.active)
        p.speak(['Again.']);p.stop()
        self.assertEqual(done,[True,False])


if __name__=='__main__':unittest.main()
