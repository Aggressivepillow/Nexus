"""Voice timing traces keep durations only."""
import unittest

from sc_copilot import voice_latency
from sc_copilot.voice_latency import Trace, report, model_note


class Clock:
    def __init__(self):self.t=100.0
    def __call__(self):return self.t


class VoiceLatencyTests(unittest.TestCase):
    def setUp(self):voice_latency.HISTORY.clear()
    def test_summary_and_report(self):
        self.assertIn('No voice exchanges',report())
        c=Clock();t=Trace('wake',clock=c)
        for step,dt in (('speech_end',2.0),('transcribed',0.4),('first_text',0.9),('first_audio',0.5)):
            c.t+=dt;t.mark(step)
        t.mark('first_audio');t.mark('bogus');c.t+=3;t.note('Model load 6.0s.')
        summary=t.finish()
        self.assertIn('1.8s from end of speech to first spoken word',summary)
        self.assertIn('transcribed +0.4s',summary);self.assertIn('Model load',summary)
        self.assertIn('Median wait from end of speech to first spoken word: 1.8s over 1',report())
        t.finish();self.assertEqual(len(voice_latency.HISTORY),1)

    def test_since_and_brief_for_playtest_steps(self):
        voice_latency.HISTORY.clear();self.addCleanup(voice_latency.HISTORY.clear)
        def trace(start,waits):
            clock=[start];t=voice_latency.Trace(clock=lambda:clock[0])
            for step,dt in zip(('speech_end','transcribed','first_text','first_audio'),waits):clock[0]+=dt;t.mark(step)
            t.finish();return t
        trace(10,(1,0.5,1.0,0.5));trace(50,(1,0.3,0.6,0.3));trace(60,(1,0.4,2.0,0.6))
        self.assertEqual(voice_latency.brief([]),'')
        self.assertEqual(len(voice_latency.since(40)),2)
        text=voice_latency.brief(voice_latency.since(40))
        self.assertIn('2 voice answers: 3.0s to first spoken word (1.2-3.0s)',text);self.assertIn('(medians)',text)
        self.assertIn('transcribe 0.4s',text)
        single=voice_latency.brief(voice_latency.since(55));self.assertIn('1 voice answer: 3.0s',single);self.assertNotIn('medians',single)
        silent=voice_latency.Trace(clock=lambda:70.0);silent.mark('speech_end');silent.mark('transcribed')
        self.assertIn('none reached a spoken reply',voice_latency.brief([silent]))

    def test_pause_before_recognition_is_counted(self):
        c=Clock();t=Trace('open mic',clock=c);c.t+=3;t.mark('speech_end',0.7);t.mark('listened')
        for step,dt in (('transcribed',0.1),('first_text',0.5),('first_audio',0.4)):c.t+=dt;t.mark(step)
        self.assertIn('1.7s from end of speech',t.finish());self.assertIn('pause over +0.7s; transcribed +0.1s',t.summary())
        self.assertIn('pause 0.7s, transcribe 0.1s',voice_latency.brief([t]))

    def test_model_note(self):
        self.assertIn('Model load 6.2s',model_note({'load_duration_ms':6200,'generated_tokens_per_second':31.4}))
        self.assertEqual(model_note({'load_duration_ms':20}),'')
        self.assertEqual(model_note(None),'')


if __name__=='__main__':unittest.main()
