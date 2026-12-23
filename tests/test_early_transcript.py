"""Recognition that starts during the pause: used only when it heard everything, never otherwise. No model, microphone or speaker."""
import importlib.util
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.early_transcript import EarlyTranscript,MAX_RUNS,certain
from sc_copilot.voice_endpoint import Endpointer
from test_open_mic import tone,quiet

SAID=json.dumps({'text':'landing gear down','warnings':[]})


class EarlyTranscriptTests(unittest.TestCase):
    def setUp(self):
        self.audio=bytearray();self.e=Endpointer(silence_ms=700);self.early=EarlyTranscript();self.read=[]
        self.hear(quiet(400)+tone(900))

    def hear(self,pcm):self.audio.extend(pcm);self.e.feed(pcm)

    def tick(self,key='k'):
        if not self.early.due(self.e):return False
        self.early.start(self.e,lambda:bytes(self.audio),lambda pcm:self.read.append(pcm) or SAID,key)
        self.early.job.thread.join();return True

    def test_starts_in_the_pause_and_is_used_when_the_player_was_done(self):
        self.assertFalse(self.tick());self.hear(quiet(150));self.assertFalse(self.tick())      # a gap between words
        self.hear(quiet(150));self.assertTrue(self.tick());self.assertFalse(self.tick())       # once per pause
        early=len(self.audio);self.hear(quiet(500));self.assertTrue(self.e.done)
        job=self.early.take(self.e,'k')
        self.assertEqual(job.result(),SAID);self.assertEqual(self.read,[bytes(self.audio[:early])])
        self.assertIsNone(self.early.take(self.e,'k'))

    def test_dropped_when_the_player_goes_on(self):
        self.hear(quiet(300));self.assertTrue(self.tick())
        self.hear(tone(600)+quiet(800));self.assertTrue(self.e.done)
        self.assertIsNone(self.early.take(self.e,'k'))

    def test_second_pause_gets_its_own_run_and_then_no_more(self):
        for _ in range(MAX_RUNS):
            self.hear(quiet(300));self.assertTrue(self.tick());self.hear(tone(400))
        self.hear(quiet(300));self.assertFalse(self.tick())
        self.assertEqual(len(self.read),MAX_RUNS)

    def test_dropped_when_a_soft_word_followed(self):
        self.hear(quiet(300));self.assertTrue(self.tick())
        soft=self.e.threshold()*0.8
        self.hear(tone(200,soft*1.414)+quiet(400));self.assertTrue(self.e.done);self.assertEqual(self.e.quiet_run*30,690)
        self.assertIsNone(self.early.take(self.e,'k'))

    def test_dropped_for_other_settings_or_another_capture(self):
        self.hear(quiet(300));self.tick();self.hear(quiet(500))
        self.assertIsNone(self.early.take(self.e,'other model'))
        self.e=Endpointer(silence_ms=700);self.audio.clear();self.hear(quiet(400)+tone(900)+quiet(300));self.assertTrue(self.tick())
        self.assertIsNone(self.early.take(Endpointer(),'k'))

    def test_doubtful_empty_or_failed_results_are_not_used(self):
        self.assertEqual(certain(SAID),SAID)
        for value in (None,'','broken',json.dumps({'text':' ','warnings':[]}),json.dumps({'text':'hello','warnings':['low confidence']})):self.assertIsNone(certain(value))
        self.hear(quiet(300))
        def broken(_):raise RuntimeError('no model')
        self.early.due(self.e);self.early.start(self.e,lambda:b'',broken,'k');self.hear(quiet(500))
        self.assertIsNone(self.early.take(self.e,'k').result())


class Recorder:
    def __init__(self):self.stream=None;self.endpointer=None;self.audio=bytearray()
    def start(self,device=None):self.stream=object()
    def stop(self):
        self.stream=None;self.endpointer=None;pcm=bytes(self.audio);self.audio.clear();return pcm
    def hear(self,pcm):self.audio.extend(pcm);self.endpointer.feed(pcm)


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        cls.app=QApplication.instance() or QApplication([]);cls.tmp=tempfile.TemporaryDirectory()
        cls.data=patch.object(desktop,'DATA',Path(cls.tmp.name));cls.data.start();cls.w=desktop.Window();cls.w.whisper_path.setText(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.w.open_capture=False;cls.w.recorder=Recorder();cls.w.close();cls.app.processEvents();cls.data.stop();cls.tmp.cleanup()

    def setUp(self):
        w=self.w;w.recorder=Recorder();w.voice_worker=None;w.early.cancel();self.calls=[];self.said=SAID
        def read(pcm,path,*,cpu_threads,vocabulary):self.calls.append((len(pcm),threading.current_thread().name));return self.said
        mocked=patch.object(w.transcriber,'transcribe_review',side_effect=read);mocked.start();self.addCleanup(mocked.stop)
        w.arm_open_listen();self.addCleanup(w.cancel_open_listen);w.endpoint_timer.stop();w.recorder.hear(quiet(400)+tone(900)+quiet(300))

    def finish(self):
        w=self.w;heard=[]
        with patch.object(w,'transcript',side_effect=heard.append):
            w.endpoint_timer.stop();w.check_endpoint();limit=time.monotonic()+10
            while w.voice_worker is not None and time.monotonic()<limit:self.app.processEvents();time.sleep(0.005)
        return heard

    def test_one_run_when_the_player_was_done(self):
        w=self.w;w.check_endpoint();self.assertIsNotNone(w.early.job);self.assertIsNotNone(w.recorder.stream)
        w.recorder.hear(quiet(500));self.assertEqual(self.finish(),[SAID])
        self.assertEqual([name for _,name in self.calls],['early-transcript'])

    def test_whole_sentence_when_the_player_went_on(self):
        w=self.w;w.check_endpoint();w.early.job.thread.join();w.recorder.hear(tone(500)+quiet(800))
        self.assertEqual(self.finish(),[SAID]);self.assertEqual(len(self.calls),2);self.assertGreater(self.calls[1][0],self.calls[0][0])

    def test_uncertain_early_text_is_heard_again_in_full(self):
        w=self.w;self.said=json.dumps({'text':'landing here down','warnings':['low confidence']});w.check_endpoint();w.early.job.thread.join()
        self.said=SAID;w.recorder.hear(quiet(500))
        self.assertEqual(self.finish(),[SAID]);self.assertEqual(len(self.calls),2)

    def test_not_with_mic_gain_and_dropped_when_listening_stops(self):
        w=self.w;w.voice_adaptive.setChecked(True);self.addCleanup(w.voice_adaptive.setChecked,False)
        w.check_endpoint();self.assertIsNone(w.early.job)
        w.voice_adaptive.setChecked(False);w.check_endpoint();self.assertIsNotNone(w.early.job)
        w.cancel_open_listen();self.assertIsNone(w.early.job)

    def test_whisper_is_loaded_when_copilot_mode_starts(self):
        done=threading.Event()
        with patch.object(self.w.transcriber,'warm',side_effect=lambda path,cpu_threads:done.set()) as warm:
            self.w.warm_listening();self.assertTrue(done.wait(5))
        self.assertEqual(warm.call_args.args,(self.tmp.name,))


if __name__=='__main__':unittest.main()
