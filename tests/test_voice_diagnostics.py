import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from sc_copilot.voice_diagnostics import microphone,playback,report
from sc_copilot.setup import WHISPER_FILES

class VoiceDiagnosticsTests(unittest.TestCase):
    def test_microphone_probe_no_stream(self):
        backend=Mock();backend.query_devices.return_value={'max_input_channels':1}
        self.assertIn('16 kHz mono int16',microphone(3,backend=backend))
        backend.check_input_settings.assert_called_once_with(device=3,channels=1,dtype='int16',samplerate=16000)
        backend.RawInputStream.assert_not_called()
    def test_microphone_unavailable(self):
        backend=Mock();backend.query_devices.side_effect=OSError('missing')
        self.assertIn('unavailable',microphone(None,backend=backend))
        backend.check_input_settings.assert_not_called()
    def test_piper_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);exe=root/'piper.exe';model=root/'voice.onnx'
            self.assertIn('piper.exe',playback(True,str(exe),str(model)))
            exe.write_bytes(b'x');model.write_bytes(b'x')
            self.assertIn('.onnx.json',playback(True,str(exe),str(model)))
            (root/'voice.onnx.json').write_bytes(b'{}')
            self.assertIn('audible playback not tested',playback(True,str(exe),str(model)))
    def test_windows_speech_presence(self):
        with tempfile.TemporaryDirectory() as folder:
            exe=Path(folder)/'powershell.exe'
            with patch('sc_copilot.voice_diagnostics.speech_command',return_value=(str(exe),[])):
                self.assertIn('missing',playback(False,'',''))
                exe.write_bytes(b'x')
                self.assertIn('system default output',playback(False,'',''))
    def test_report_voice_and_wake_boundaries(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in WHISPER_FILES:(root/name).write_bytes(b'x')
            backend=Mock();backend.query_devices.return_value={'max_input_channels':1}
            result=report(device=None,whisper=folder,phrase='?',neural=True,executable='',voices={},persona='balanced',volume=0,backend=backend)
            self.assertIn('nonempty local files present',result)
            self.assertIn('3–60 letters/spaces',result)
            self.assertIn('Muted',result)
            self.assertIn('No physical pass inferred',result)
            backend.RawInputStream.assert_not_called()
