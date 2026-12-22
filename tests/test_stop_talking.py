"""Saying "stop talking" while Nexus speaks. Synthetic audio and fake recorders only: no microphone, speaker or Whisper is used."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.stop_talking import Listener,PAD,asked,heard
from sc_copilot.copilot_voice import wake_command
from test_open_mic import quiet,tone


class Mic:
    def __init__(self):self.stream=None;self.audio=bytearray();self.endpointer=None;self.opened=[]
    def start(self,device=None):self.opened.append(device);self.stream=object();self.audio.clear()
    def stop(self):self.stream=None;self.audio.clear();self.endpointer=None;return b''
    def hear(self,pcm):self.audio.extend(pcm);self.endpointer.feed(pcm)


class PhraseTests(unittest.TestCase):
    def test_what_counts_as_stop(self):
        for text in ('Stop.','stop talking','Stop speaking, please.','Be quiet!','Nexus, stop.','okay stop','Shut up.','Quiet.',"That's enough.",'Stop, stop, stop!','can you stop talking'):
            self.assertTrue(asked(text),text)
        for text in ('','stop mining','stop the engines','stop suggesting that','cancel action','self destruct','full stop ahead','how do I stop bleeding',"don't stop",None):
            self.assertFalse(asked(text),text)

    def test_its_own_voice_does_not_stop_it(self):
        self.assertFalse(heard('Please be quiet','Tell them to please be quiet in the hangar.'))
        self.assertFalse(heard('then I told him to stop talking','Then I told him to stop talking.'))
        self.assertTrue(heard('the next refuel stop is stop talking','The next refuel stop is Everus Harbor.'))   # player over speakers
        self.assertTrue(heard('Stop','The next refuel stop is Everus Harbor.'))
        self.assertFalse(heard('the next refuel stop','Nothing.'))

    def test_never_a_game_action(self):
        for text in ('stop','stop talking','be quiet'):self.assertEqual(wake_command(text,('low confidence',)),'quiet')
        self.assertNotEqual(wake_command('stop mining'),'quiet')


class ListenerTests(unittest.TestCase):
    def run_phrase(self,text,pcm=None,later=1):
        mic=Mic();seen=[]
        def transcribe(data):seen.append(data);return text
        l=Listener(mic,transcribe);self.assertFalse(l.tick(1,'headset'));self.assertEqual(mic.opened,['headset'])
        mic.hear(quiet(400)+(pcm or tone(400))+quiet(500));self.assertFalse(l.tick(1,'headset'))
        if l.thread is not None:l.thread.join(5)
        return l,mic,seen,l.tick(later,'headset')

    def test_a_short_word_is_heard(self):
        l,mic,seen,stop=self.run_phrase('Stop.');self.assertTrue(stop)
        self.assertGreaterEqual(len(seen[0]),PAD);l.close();self.assertIsNone(mic.stream)

    def test_other_words_are_thrown_away(self):
        l,mic,_,stop=self.run_phrase('landing gear down');self.assertFalse(stop);self.assertEqual(len(mic.audio),0)

    def test_a_stop_meant_for_the_last_sentence_does_not_cut_a_new_warning(self):
        self.assertFalse(self.run_phrase('stop',later=2)[3])

    def test_silence_is_not_transcribed_and_long_sound_is_checked_in_pieces(self):
        mic=Mic();seen=[];l=Listener(mic,lambda pcm:seen.append(pcm) or 'x');l.tick(1,None)
        mic.hear(quiet(2000));l.tick(1,None);self.assertIsNone(l.thread)
        mic.hear(tone(3300));l.tick(1,None);l.thread.join(5);self.assertEqual(len(seen),1)

    def test_no_microphone_is_tried_once_for_each_thing_said(self):
        mic=Mic();calls=[]
        def fail(device):calls.append(1);raise OSError('no device')
        mic.start=fail;l=Listener(mic,str)
        for _ in range(5):self.assertFalse(l.tick(1,None))
        self.assertEqual(len(calls),1);l.tick(2,None);self.assertEqual(len(calls),2)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopStopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        cls.app=QApplication.instance() or QApplication([]);cls.dir=tempfile.TemporaryDirectory();cls.patch=patch.object(desktop,'DATA',Path(cls.dir.name));cls.patch.start()
        cls.w=desktop.Window()

    @classmethod
    def tearDownClass(cls):
        cls.w.copilot_saved=None;cls.w.close();cls.patch.stop();cls.dir.cleanup()

    def test_listens_only_while_talking_in_always_mode(self):
        w=self.w;mic=Mic();w.stop_listener.recorder=mic;w.whisper_path.setText('model');w.listen_mode.setCurrentIndex(w.listen_mode.findData('always'))
        with patch.object(w,'talking',return_value=True) as talking:
            w.stop_tick();self.assertIsNone(mic.stream)                      # co-pilot mode is off
            w.copilot_saved={};w.watch_for_stop('A long answer.');w.stop_timer.stop();w.stop_tick();self.assertIsNotNone(mic.stream)
            w.voice_stop.setChecked(False);w.stop_tick();self.assertIsNone(mic.stream);w.voice_stop.setChecked(True)
            w.stop_tick();self.assertIsNotNone(mic.stream)
            w.stop_timer.start();talking.return_value=False;w.stop_tick();self.assertIsNone(mic.stream);self.assertFalse(w.stop_timer.isActive())

    def test_stop_ends_the_answer_and_leaves_the_pending_action(self):
        w=self.w;w.copilot_saved={};w.whisper_path.setText('model');pending=object()
        from threading import Event
        cancel=Event();w.voice_cancel=cancel;token=w.stream_token
        with patch.object(w,'talking',return_value=True),patch.object(w.stop_listener,'tick',return_value=True),patch.object(w.action_gate,'pending',pending):
            w.stop_tick();self.assertIs(w.action_gate.pending,pending)
        self.assertTrue(cancel.is_set());self.assertGreater(w.stream_token,token)
        w.voice_cancel=None
        for said in ('stop','be quiet'):
            with patch.object(w,'stop_talking') as stop,patch.object(w,'game_action_command') as action,patch.object(w,'speak') as speak:
                w.submit_background_voice(said,origin='wake');w.question.setText(said);w.ask()
                self.assertEqual(stop.call_count,2);action.assert_not_called();speak.assert_not_called()


if __name__=='__main__':unittest.main()
