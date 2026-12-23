"""A lost microphone or speaker comes back without restarting Nexus.

Fake devices only: how Windows reports an unplugged headset is not tested here.
"""
import importlib.util
import os
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.sound_recovery import FIRST,LIMIT,SILENT,Flow,Retry


class RuleTests(unittest.TestCase):
    def test_tries_again_soon_then_less_often_and_starts_over_once_it_works(self):
        retry=Retry();now=0.0;waits=[]
        for _ in range(8):
            retry.failed(now);retry.failed(now+0.5)      # a second failure while waiting changes nothing
            waits.append(retry.due-now);self.assertFalse(retry.ready(now));now=retry.due;self.assertTrue(retry.ready(now));retry.tried()
        self.assertEqual(waits[:3],[FIRST,FIRST*2,FIRST*4]);self.assertEqual(waits[-1],LIMIT)
        retry.works();retry.failed(now);self.assertEqual(retry.due-now,FIRST)

    def test_a_change_of_devices_ends_a_long_wait_but_starts_none(self):
        retry=Retry();retry.soon(5);self.assertFalse(retry.waiting)
        retry.failed(5);retry.soon(6);self.assertTrue(retry.ready(6))

    def test_an_open_microphone_without_sound_is_lost(self):
        flow=Flow();capture=types.SimpleNamespace(frames=0)
        self.assertFalse(flow.lost(capture,10));self.assertFalse(flow.lost(capture,10+SILENT-0.1))
        capture.frames=1;self.assertFalse(flow.lost(capture,10+SILENT));self.assertFalse(flow.lost(capture,12+SILENT))
        self.assertTrue(flow.lost(capture,10+2*SILENT))
        self.assertFalse(flow.lost(types.SimpleNamespace(frames=1),10+2*SILENT))      # the next capture starts afresh


class FakeRecorder:
    working=True
    def __init__(self):self.stream=None;self.endpointer=None;self.device='unset'
    def start(self,device=None):
        if not self.working:raise OSError('no device')
        self.stream=object();self.device=device
    def stop(self):self.stream=None;self.endpointer=None;return b''


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        cls.app=QApplication.instance() or QApplication([]);cls.tmp=tempfile.TemporaryDirectory()
        cls.data=patch.object(desktop,'DATA',Path(cls.tmp.name));cls.data.start()
        cls.w=desktop.Window();cls.w.copilot_enabling=True;cls.w.tray_wake.setChecked(True);cls.w.copilot_enabling=False;cls.w.whisper_path.setText(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.w.copilot_saved=None;cls.w.recorder=FakeRecorder();cls.w.close();cls.app.processEvents();cls.data.stop();cls.tmp.cleanup()

    def setUp(self):
        from sc_copilot.sound_recovery_qt import SoundRecovery
        w=self.w;w.sound.close();w.sound=SoundRecovery(w);w.copilot_saved=[False]*4;w.background_wake_deadline=w.conversation_deadline=time.monotonic()+600
        w.recorder=FakeRecorder();w.open_capture=False;w.listen_mode.setCurrentIndex(w.listen_mode.findData('always'));w.kokoro_broken=False
        self.found=[(1,'Webcam'),(4,'Headset')];self.scans=0
        def rescan():self.scans+=1;return True
        for target,new in (('sc_copilot.voice.rescan',rescan),('sc_copilot.voice.devices',lambda:list(self.found))):
            p=patch(target,new);p.start();self.addCleanup(p.stop)
        w.mic.clear();w.mic.addItem('System default',None)
        for number,name in self.found:w.mic.addItem(f'{number}: {name}',number)
        w.mic.setCurrentIndex(2)

    def tearDown(self):
        w=self.w;w.sound.close();w.timer.stop();w.endpoint_timer.stop();w.conversation_timer.stop();w.kokoro=None;w.kokoro_broken=False

    def later(self,seconds):
        real=time.monotonic();return patch('sc_copilot.sound_recovery_qt.time.monotonic',lambda:real+seconds)

    def test_a_microphone_that_goes_silent_is_closed_and_opened_again(self):
        w=self.w;w.conversation_tick();self.assertTrue(w.open_capture);self.assertEqual(w.recorder.device,4)
        w.check_endpoint();self.assertIsNotNone(w.recorder.stream)
        with self.later(SILENT+1):w.check_endpoint()
        self.assertIsNone(w.recorder.stream);self.assertTrue(w.sound.mic.waiting);self.assertIn('stopped sending sound',w.voice_status.text())
        w.conversation_tick();self.assertIsNone(w.recorder.stream)      # not before the device list was read again
        self.found=[(1,'Webcam'),(2,'New thing'),(5,'Headset')]
        with self.later(2*SILENT+FIRST+2):w.sound.tick()
        self.assertEqual(self.scans,1);w.conversation_tick();self.assertEqual(w.recorder.device,5)      # the same headset under its new number

    def test_the_windows_default_stands_in_until_the_chosen_microphone_is_back(self):
        w=self.w;w.recorder.working=False;w.conversation_tick();self.assertTrue(w.sound.mic.waiting)
        self.found=[(1,'Webcam')];w.recorder.working=True
        with self.later(FIRST+1):w.sound.tick()
        self.assertIn('Microphone not found: Headset',w.voice_status.text());w.conversation_tick();self.assertIsNone(w.recorder.device)
        self.found=[(1,'Webcam'),(3,'Headset')];w.sound.look()      # Windows says something was plugged in
        self.assertEqual(w.mic.currentData(),3);self.assertEqual(w.sound.missing,'')

    def test_a_speaker_missing_at_the_start_is_picked_when_it_appears(self):
        w=self.w;box=w.audio_output;w.sound.speaker='Headset speaker'
        def outputs(names):
            def refresh(again=False):
                box.clear();box.addItem('System default',None)
                for name in names:box.addItem(name,name)
            return patch.object(w,'refresh_outputs',refresh)
        with outputs(['Monitor']):w.sound.look()
        self.assertEqual((box.currentIndex(),w.sound.speaker),(0,'Headset speaker'))
        with outputs(['Monitor','Headset speaker']):w.sound.look()
        self.assertEqual((box.currentText(),w.sound.speaker),('Headset speaker',''));box.setCurrentIndex(0)

    def test_picking_another_microphone_ends_the_wait_for_the_old_one(self):
        w=self.w;w.sound.missing='Headset';w.sound.mic_failed();w.sound.chosen()
        self.assertEqual(w.sound.missing,'');self.assertFalse(w.sound.mic.waiting)

    def test_a_lost_speaker_does_not_end_the_natural_voice_for_the_session(self):
        w=self.w;w.kokoro=types.SimpleNamespace(speaker=types.SimpleNamespace(device_lost=True),active=False,stop=lambda **k:None)
        w.kokoro_failed();self.assertTrue(w.kokoro_broken)
        w.sound.tick();self.assertTrue(w.kokoro_broken)
        with self.later(FIRST+1):w.sound.tick()
        self.assertFalse(w.kokoro_broken)
        w.kokoro.speaker.device_lost=False;w.kokoro_failed()      # a voice that can't be loaded stays off, as before
        with self.later(LIMIT*3):w.sound.tick()
        self.assertTrue(w.kokoro_broken)

    def test_waits_while_someone_talks_and_stops_when_all_is_well(self):
        w=self.w;w.sound.mic_failed()
        with patch.object(w,'rescan_sound',return_value=False),self.later(FIRST+1):w.sound.tick()
        self.assertTrue(w.sound.mic.waiting)
        with self.later(FIRST+1):w.sound.tick();w.sound.tick()
        self.assertFalse(w.sound.timer.isActive());self.assertEqual(self.scans,1)


if __name__=='__main__':unittest.main()
