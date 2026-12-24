"""An answer cut off by a warning goes on afterwards. Fake voice and sound device; nothing is heard."""
import importlib.util
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.interrupted import Held,QUIET,STALE


class HeldTests(unittest.TestCase):
    def test_waits_for_quiet_and_gives_up_on_old_answers(self):
        held=Held(100,['Rest.'])
        self.assertEqual(held.due(101,True),'wait');self.assertEqual(held.due(102,False),'wait')
        self.assertEqual(held.due(102+QUIET/2,True),'wait');self.assertEqual(held.due(104,False),'wait')     # a new warning restarts the wait
        self.assertEqual(held.due(104.1+QUIET,False),'say');self.assertEqual(held.due(101+STALE,False),'drop')


@unittest.skipUnless(importlib.util.find_spec('PySide6') and importlib.util.find_spec('numpy'),'n/a on this platform: voice dependencies (numpy) are installed and tested on Windows CI')
class ResumeDesktopTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        import numpy as np
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        from sc_copilot.kokoro_qt import KokoroPlayback
        from sc_copilot.kokoro_voice import Speaker
        self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        data=patch.object(desktop,'DATA',Path(self.tmp.name));data.start();self.addCleanup(data.stop)
        self.w=w=desktop.Window();self.addCleanup(w.close)
        spoken=self.spoken=[]
        class Engine:
            def synth(self,text,*args,**kwargs):spoken.append(text);return np.ones(48000,dtype=np.float32)*0.1
        gate=self.gate=threading.Event();gate.set()      # cleared: the sound stands still, so a test can cut in
        class Output:
            def __init__(self,device=None):pass
            def write(self,block):gate.wait(10);time.sleep(0.01)
            def close(self):pass
        w.kokoro=KokoroPlayback(None,'nexus_signature',speaker=Speaker(Engine,Output))
        self.addCleanup(w.kokoro.speaker.close)
        w.kokoro.speaker.on_event=lambda kind,gen:w.kokoro._event.emit(kind,gen)
        w.kokoro.completed.connect(w.kokoro_finished)
        playback=patch.object(w,'kokoro_playback',return_value=w.kokoro);playback.start();self.addCleanup(playback.stop)
        w.kokoro.speaker.configure(clips=False)

    def until(self,condition):
        end=time.monotonic()+20
        while not condition() and time.monotonic()<end:self.app.processEvents();time.sleep(0.01)
        self.assertTrue(condition())

    def test_the_rest_of_an_answer_follows_the_warning(self):
        w=self.w
        self.gate.clear()
        w.speak('The first sentence of the answer. The second sentence of the answer.')
        self.until(lambda:'The second sentence of the answer.' in self.spoken)
        w.speak('Collision warning!',mood='urgent');self.gate.set()
        self.assertIsNotNone(w.held);self.assertIn('The second sentence of the answer.',w.held.sentences)
        del self.spoken[:]
        self.until(lambda:w.held is None and not w.talking())
        self.assertEqual(self.spoken[0],'Collision warning!')
        self.assertEqual(self.spoken[-1],'The second sentence of the answer.')

    def test_stop_talking_and_a_new_reply_drop_it(self):
        w=self.w
        for drop in (w.stop_talking,lambda:w.speak('Something else entirely.')):
            w.speak('A long answer to a question.');w.speak('Collision warning!',mood='urgent')
            self.assertIsNotNone(w.held);drop();self.assertIsNone(w.held);w.stop_speech()

    def test_an_answer_still_being_written_is_kept_and_finished(self):
        from sc_copilot.speech_stream import SentenceStream
        w=self.w;w.stream_sentences=SentenceStream('high');token=w.stream_token
        w.worker=object()
        w.stream_text('The first part is here. ',token)
        w.speak('Collision warning!',mood='urgent')
        w.stream_text('The second part comes during the warning. ',token)
        self.assertTrue(w.end_stream_speech('The first part is here. The second part comes during the warning. And the end.',False))
        w.worker=None
        self.assertIn('The second part comes during the warning.',w.held.sentences)
        self.until(lambda:w.held is None and not w.talking())
        self.assertEqual(self.spoken[-1],'The second part comes during the warning.')

    def test_an_answer_not_streamed_is_said_after_the_warning(self):
        from sc_copilot.speech_stream import SentenceStream
        w=self.w;w.stream_sentences=SentenceStream('high');w.worker=object()
        w.speak('Collision warning!',mood='urgent')
        self.assertTrue(w.end_stream_speech('The Gladius has two guns.',False));w.worker=None
        self.until(lambda:w.held is None and not w.talking())
        self.assertEqual(self.spoken[-1],'The Gladius has two guns.')


if __name__=='__main__':unittest.main()
