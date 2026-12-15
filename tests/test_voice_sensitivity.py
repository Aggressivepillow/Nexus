import struct
import unittest
from sc_copilot.voice_training import audio_metrics,noise_baseline,evaluate_trial
from sc_copilot.voice_sensitivity import prepare,gain_plan
from sc_copilot.voice import RATE

class VoiceSensitivityTests(unittest.TestCase):
    def pcm(self,value,seconds=1):
        return struct.pack('<h',value)*RATE*seconds

    def test_boost_bounded_and_no_clipping(self):
        baseline=noise_baseline(self.pcm(20,3))
        raw=self.pcm(500)
        adjusted,gain,_=prepare(raw,baseline)
        self.assertEqual(gain,12.0)
        self.assertEqual(len(adjusted),len(raw))
        self.assertEqual(audio_metrics(adjusted)['clipped_pct'],0)
        self.assertAlmostEqual(audio_metrics(adjusted)['peak_dbfs']-audio_metrics(raw)['peak_dbfs'],12.0,places=1)

    def test_peak_headroom(self):
        baseline=noise_baseline(self.pcm(50,3))
        adjusted,gain,_=prepare(self.pcm(5000),baseline)
        self.assertGreater(gain,0)
        self.assertAlmostEqual(audio_metrics(adjusted)['peak_dbfs'],-12.0,places=2)

    def test_no_gain_for_missing_noisy_clipped_or_silent_input(self):
        quiet=noise_baseline(self.pcm(20,3))
        noisy=noise_baseline(self.pcm(400,3))
        for raw,baseline in ((self.pcm(500),None),(self.pcm(500),noisy),(self.pcm(32767),quiet),(self.pcm(0),quiet),(self.pcm(10000),quiet),(self.pcm(500),noise_baseline(self.pcm(0,3)))):
            actual,gain,_=prepare(raw,baseline)
            self.assertEqual(gain,0)
            self.assertEqual(actual,raw)

    def test_opt_in_training_uses_adjusted_pcm(self):
        class Fake:
            def transcribe(self,pcm,path,*,cpu_threads):
                self.last_pcm=pcm
                return 'Check fuel'
        raw=self.pcm(500)
        baseline=noise_baseline(self.pcm(20,3))
        f=Fake()
        off=evaluate_trial(f,raw,'local','Check fuel',baseline=baseline)
        self.assertEqual(f.last_pcm,raw)
        self.assertIn('Digital gain applied: 0.0 dB',off['report'])
        on=evaluate_trial(f,raw,'local','Check fuel',baseline=baseline,adaptive=True)
        self.assertNotEqual(f.last_pcm,raw)
        self.assertIn('Digital gain applied: 12.0 dB',on['report'])
