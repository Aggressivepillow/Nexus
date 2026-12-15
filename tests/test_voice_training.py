import struct
import unittest
from sc_copilot.voice_training import PHRASES,audio_metrics,word_errors,evaluate
from sc_copilot.voice import RATE

class VoiceTrainingTests(unittest.TestCase):
    def test_word_errors(self):
        self.assertEqual(word_errors('Check Quantum Fuel.','check quantum fuel'),(0,3))
        self.assertEqual(word_errors('Check Quantum Fuel','check fuel'),(1,3))
        self.assertEqual(word_errors('Check Quantum Fuel','check hydrogen fuel now'),(2,3))
        self.assertEqual(word_errors('Check Quantum Fuel',''),(3,3))

    def test_silence_and_clipping(self):
        quiet=audio_metrics(b'\x00\x00'*RATE)
        self.assertEqual(quiet['seconds'],1)
        self.assertIsNone(quiet['peak_dbfs'])
        self.assertIsNone(quiet['rms_dbfs'])
        self.assertEqual(quiet['clipped_pct'],0)
        loud=audio_metrics(struct.pack('<hh',-32768,0))
        self.assertEqual(loud['peak_dbfs'],0)
        self.assertEqual(loud['clipped_pct'],50)

    def test_invalid_recordings_and_reference(self):
        for data in (b'',b'x','not bytes'):
            with self.assertRaises(ValueError):audio_metrics(data)
        with self.assertRaises(ValueError):word_errors('','speech')

    def test_local_evaluation(self):
        class Fake:
            def transcribe(self,pcm,path,*,cpu_threads):
                self.called=(len(pcm),path,cpu_threads)
                return 'compare the Gladius and Arrow'
        fake=Fake()
        result=evaluate(fake,b'\x00\x00'*RATE,'local',PHRASES[1],cpu_threads=1)
        self.assertEqual(fake.called,(2*RATE,'local',1))
        self.assertIn('word error rate 0.0%',result)
        self.assertIn('no audio saved',result)
        self.assertIn('No model weights changed',result)

    def test_ambient_baseline_duration_and_clipping(self):
        from sc_copilot.voice_training import noise_baseline,calibration_report
        ambient=noise_baseline(struct.pack('<h',100)*RATE*3)
        self.assertEqual(ambient['seconds'],3)
        self.assertIn('No audio retained',calibration_report(ambient))
        for pcm in (struct.pack('<h',100)*RATE*2,struct.pack('<h',32767)*RATE*3):
            with self.assertRaises(ValueError):noise_baseline(pcm)

    def test_relative_level_not_snr(self):
        from sc_copilot.voice_training import noise_baseline,level_comparison
        ambient=noise_baseline(struct.pack('<h',100)*RATE*3)
        speech=audio_metrics(struct.pack('<h',1000)*RATE)
        result=level_comparison(speech,ambient)
        self.assertIn('+20.0 dB',result)
        self.assertIn('not measured speech SNR',result)
        self.assertIn('No matching',level_comparison(speech,None))

    def test_digital_silence_comparison(self):
        from sc_copilot.voice_training import noise_baseline,level_comparison
        ambient=noise_baseline(b'\x00\x00'*RATE*3)
        speech=audio_metrics(struct.pack('<h',1000)*RATE)
        self.assertIn('digital silence',level_comparison(speech,ambient))
