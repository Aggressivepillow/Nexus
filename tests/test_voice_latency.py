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

    def test_model_note(self):
        self.assertIn('Model load 6.2s',model_note({'load_duration_ms':6200,'generated_tokens_per_second':31.4}))
        self.assertEqual(model_note({'load_duration_ms':20}),'')
        self.assertEqual(model_note(None),'')


if __name__=='__main__':unittest.main()
