import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch, Mock
from sc_copilot.voice import wav_bytes, speech_request, wake_request, Transcriber, Recorder, MAX_BYTES, RATE
from sc_copilot.settings import load, save, validate

class VoiceTests(unittest.TestCase):
    def test_cancelled_transcript_generation(self):
        from sc_copilot.voice_review import TranscriptGate
        gate=TranscriptGate()
        old=gate.generation
        self.assertTrue(gate.current(old))
        gate.cancel()
        self.assertFalse(gate.current(old))
        self.assertFalse(gate.current(None))
        self.assertTrue(gate.current(gate.generation))
        gate.cancel()
        self.assertFalse(gate.current(old))

    def test_bounded_spoken_reply(self):
        from sc_copilot.voice_review import reply_for_speech
        self.assertEqual(reply_for_speech(' Short answer. '),'Short answer.')
        original='A complete sentence. '*200
        spoken=reply_for_speech(original)
        self.assertLessEqual(len(spoken),1200)
        self.assertTrue(spoken.endswith('Full response is available in the text output.'))
        self.assertTrue(spoken.split('…')[0].endswith('.'))
        self.assertTrue(original.startswith(spoken.split('…')[0]))
        self.assertLessEqual(len(reply_for_speech('x'*5000)),1200)

    def test_wav_format(self):
        data=b'\x01\x00'*RATE
        with wave.open(io.BytesIO(wav_bytes(data))) as f:
            self.assertEqual((f.getnchannels(),f.getsampwidth(),f.getframerate()),(1,2,RATE))
            self.assertEqual(f.readframes(RATE),data)
    def test_reject_bad_buffer(self):
        for data in (b'1',b'\0'*(MAX_BYTES+2)):
            with self.assertRaises(ValueError):wav_bytes(data)
    def test_speech_payload_is_data(self):
        text='\"; $(Start-Process calc); 日本語'
        self.assertEqual(json.loads(speech_request(text))['text'],text)
        with self.assertRaises(ValueError):speech_request('x',rate=11)
    def test_wake_validation(self):
        self.assertEqual(json.loads(wake_request('hey copilot'))['phrase'],'hey copilot')
        with self.assertRaises(ValueError):wake_request('x; $env:PATH')
    def test_missing_model_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):Transcriber().transcribe(b'\0'*RATE,d)
    def test_transcriber_short_clip(self):
        self.assertEqual(Transcriber().transcribe(b'\0'*20,'missing'),'')
    def test_mocked_transcription(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ('model.bin','config.json','tokenizer.json','preprocessor_config.json'):(Path(d)/n).touch()
            lib=Mock(); model=lib.WhisperModel.return_value; model.transcribe.return_value=([Mock(text=' hello ')],None)
            with patch.dict('sys.modules',{'faster_whisper':lib}):
                t=Transcriber(); self.assertEqual(t.transcribe(b'\0'*RATE,d),'hello'); self.assertEqual(t.transcribe(b'\0'*RATE,d),'hello')
            self.assertEqual(lib.WhisperModel.call_count,1); self.assertTrue(lib.WhisperModel.call_args.kwargs['local_files_only'])
            audio=model.transcribe.call_args.args[0]
            try:import numpy
            except ImportError:numpy=None
            if numpy is not None:   # PyAV 19 breaks faster-whisper's WAV decoding, so pass a float32 array
                self.assertIsInstance(audio,numpy.ndarray);self.assertEqual(audio.dtype,numpy.float32);self.assertEqual(len(audio),RATE//2)
            with patch.dict('sys.modules',{'faster_whisper':lib}):
                self.assertEqual(t.transcribe(b'\0'*RATE,d,cpu_threads=1),'hello')
                self.assertEqual(t.transcribe(b'\0'*RATE,d,cpu_threads=1),'hello')
            self.assertEqual(lib.WhisperModel.call_count,2)
            self.assertEqual(lib.WhisperModel.call_args.kwargs['cpu_threads'],1)
    def test_mocked_recording_limit_and_stop(self):
        lib=Mock(); stream=lib.RawInputStream.return_value
        with patch.dict('sys.modules',{'sounddevice':lib}):
            r=Recorder(); r.start(); callback=lib.RawInputStream.call_args.kwargs['callback']; status=Mock(input_overflow=False)
            callback(b'\0'*(MAX_BYTES+2),0,None,status)
            self.assertEqual(len(r.stop()),MAX_BYTES); stream.close.assert_called_once(); self.assertIsNone(r.stream); self.assertEqual(len(r.audio),0)
    def test_ui_font_size(self):
        self.assertEqual(validate({'ui_font_size':22})['ui_font_size'],22)
        self.assertEqual(validate({'ui_font_size':100})['ui_font_size'],19)
        self.assertEqual(validate({'ui_font_size':True})['ui_font_size'],19)

    def test_settings_validation_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'settings.json'; self.assertTrue(load(p)['speak_replies']); save(p,{'model':'foo','volume':101,'speak_replies':False,'api_key':'secret'}); data=load(p)
            self.assertEqual(data['model'],'foo'); self.assertEqual(data['volume'],80); self.assertFalse(data['speak_replies']); self.assertNotIn('api_key',data)
            p.write_text('{bad'); self.assertTrue(load(p)['speak_replies'])

    def test_voice_on_by_default_and_saved_choices_kept(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'settings.json'
            p.write_text(json.dumps({'model':'qwen2.5:14b','speak_replies':False,'speak_alerts':False}))   # saved by 0.8.4
            data=load(p);self.assertFalse(data['speak_replies']);self.assertTrue(data['copilot_on_launch']);self.assertEqual(data['model'],'qwen2.5:14b')
            save(p,{**data,'copilot_on_launch':False});self.assertFalse(load(p)['copilot_on_launch'])
            self.assertTrue(load(Path(d)/'new.json')['speak_alerts'])

    def test_recognition_segment_warnings(self):
        from types import SimpleNamespace
        from sc_copilot.voice_review import segment_warnings
        clean=SimpleNamespace(avg_logprob=-0.2,no_speech_prob=0.1,compression_ratio=1.2)
        self.assertEqual(segment_warnings(clean),())
        bad=SimpleNamespace(avg_logprob=-1.2,no_speech_prob=0.8,compression_ratio=3.0)
        self.assertEqual(len(segment_warnings(bad)),3)
        self.assertIn('missing or invalid recognition diagnostics',segment_warnings(SimpleNamespace()))
        clean.avg_logprob=float('nan')
        self.assertIn('missing or invalid recognition diagnostics',segment_warnings(clean))

    def test_review_result_validation(self):
        from sc_copilot.voice_review import decode_review
        self.assertEqual(decode_review('{"text":"Gladius","warnings":[]}'),('Gladius',()))
        for raw in ('Gladius','{}','{"text":"Gladius","warnings":null}','{"text":1,"warnings":[]}'):
            with self.assertRaises(ValueError):decode_review(raw)

    def test_transcriber_review_aggregates_and_resets(self):
        from sc_copilot.voice_review import decode_review
        with tempfile.TemporaryDirectory() as d:
            for n in ('model.bin','config.json','tokenizer.json','preprocessor_config.json'):(Path(d)/n).touch()
            lib=Mock();model=lib.WhisperModel.return_value
            model.transcribe.return_value=([Mock(text='hello',avg_logprob=-0.2,no_speech_prob=0.1,compression_ratio=1.2),Mock(text='pilot',avg_logprob=-1.5,no_speech_prob=0.1,compression_ratio=1.2)],None)
            with patch.dict('sys.modules',{'faster_whisper':lib}):
                t=Transcriber()
                text,warnings=decode_review(t.transcribe_review(b'\0'*RATE,d))
                self.assertEqual(text,'hello pilot')
                self.assertIn('low token likelihood',warnings)
                model.transcribe.return_value=([Mock(text='hello',avg_logprob=-0.2,no_speech_prob=0.1,compression_ratio=1.2)],None)
                self.assertEqual(decode_review(t.transcribe_review(b'\0'*RATE,d)),('hello',()))
                self.assertTrue(decode_review(t.transcribe_review(b'\0'*20,d))[1])
