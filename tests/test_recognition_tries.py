"""Unclear speech must not make recognition many times slower (a 4 s reply measured on 2026-12-23)."""
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.voice import RATE,Transcriber


class TriesTests(unittest.TestCase):
    def test_at_most_one_cheap_second_try(self):
        from sc_copilot.setup import WHISPER_FILES
        seen={}
        class Model:
            def __init__(self,*a,**k):pass
            def transcribe(self,audio,**options):seen.update(options);return iter([types.SimpleNamespace(text='hello')]),None
        with tempfile.TemporaryDirectory() as folder,patch('sc_copilot.voice.whisper_model_class',lambda:Model),patch('sc_copilot.voice_review.segment_warnings',lambda s:()):
            for name in WHISPER_FILES:(Path(folder)/name).write_bytes(b'x')
            self.assertEqual(Transcriber().transcribe(bytes(RATE*2),folder),'hello')
        self.assertEqual(seen['temperature'][0],0.0);self.assertLessEqual(len(seen['temperature']),2);self.assertEqual(seen['best_of'],1)


if __name__=='__main__':unittest.main()
