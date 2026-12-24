"""Always-listening co-pilot capture without a wake word (owner request 2026-12-20).

Synthetic PCM and a fake recorder only: no microphone, Whisper, game or model is used, so this does not stand in for
live acceptance with real room noise.
"""
import importlib.util
import json
import math
import os
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import open_mic, settings
from sc_copilot.voice_endpoint import Endpointer, FRAME, RATE


def tone(ms, amplitude=6000):
    n=RATE*ms//1000
    return struct.pack('<%dh'%n,*(int(amplitude*math.sin(2*math.pi*220*i/RATE)) for i in range(n)))

def quiet(ms):
    n=RATE*ms//1000
    return struct.pack('<%dh'%n,*((40 if i%2 else -40) for i in range(n)))


class PureTests(unittest.TestCase):
    def test_listen_mode_setting_defaults_to_always_and_validates(self):
        self.assertEqual(settings.DEFAULTS['listen_mode'],'always')
        self.assertEqual(settings.validate({})['listen_mode'],'always')
        self.assertEqual(settings.validate({'listen_mode':'wake'})['listen_mode'],'wake')
        self.assertEqual(settings.validate({'listen_mode':'push'})['listen_mode'],'always')
        self.assertEqual(open_mic.mode('bogus'),'always');self.assertEqual(open_mic.mode('wake'),'wake')

    def test_silence_uses_setting_or_default(self):
        self.assertEqual(open_mic.silence_ms(500),500)
        self.assertEqual(open_mic.silence_ms(0),open_mic.SILENCE_MS)
        self.assertEqual(open_mic.silence_ms('x'),open_mic.SILENCE_MS)

    def test_endpointer_records_where_speech_started_and_trim_keeps_preroll(self):
        e=Endpointer(silence_ms=700,no_speech_ms=open_mic.NO_SPEECH_MS)
        pcm=quiet(3000)+tone(1000)+quiet(1000)
        e.feed(pcm)
        self.assertTrue(e.done);self.assertEqual(e.reason,'speech ended')
        start_s=(e.speech_start_frame-1)*FRAME/RATE
        self.assertAlmostEqual(start_s,3.0,delta=0.1)
        trimmed=open_mic.trimmed(pcm,e.speech_start_frame)
        self.assertAlmostEqual(len(pcm)-len(trimmed),(e.speech_start_frame-1-open_mic.PRE_ROLL_FRAMES)*FRAME*2)
        self.assertEqual(open_mic.trimmed(pcm,None),pcm)
        self.assertEqual(open_mic.trimmed(None,5),b'')

    def test_quiet_cycle_ends_as_no_speech(self):
        e=Endpointer(silence_ms=700,no_speech_ms=open_mic.NO_SPEECH_MS)
        e.feed(quiet(open_mic.NO_SPEECH_MS+100))
        self.assertEqual(e.reason,'no speech');self.assertIsNone(e.speech_start_frame)

    def test_long_talk_is_cut_at_the_command_limit(self):
        e=Endpointer(silence_ms=700,no_speech_ms=open_mic.NO_SPEECH_MS)
        e.feed(quiet(500)+tone(5000))
        self.assertFalse(open_mic.speech_too_long(e))
        e.feed(tone(open_mic.MAX_SPEECH_MS-4000))
        self.assertTrue(open_mic.speech_too_long(e))
        self.assertFalse(open_mic.speech_too_long(None))
        self.assertLess(open_mic.NO_SPEECH_MS+open_mic.MAX_SPEECH_MS,30000)   # stays inside the 30 s audio buffer


class FakeRecorder:
    def __init__(self):self.stream=None;self.endpointer=None;self.pcm=b''
    def start(self,device=None):self.stream=object()
    def stop(self):
        self.stream=None;self.endpointer=None;pcm,self.pcm=self.pcm,b'';return pcm


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class OpenMicWindowTests(unittest.TestCase):
    # One window for the whole class: each desktop.Window is slow to build on Windows CI, which runs near its time limit.
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        cls.desktop=desktop
        cls.app=QApplication.instance() or QApplication([])
        cls.tmp=tempfile.TemporaryDirectory()
        cls.data=patch.object(desktop,'DATA',Path(cls.tmp.name));cls.data.start()
        cls.w=desktop.Window()
        cls.w.copilot_enabling=True
        cls.w.tray_wake.setChecked(True);cls.w.followup_voice.setChecked(True);cls.w.speak_alerts.setChecked(True)
        cls.w.copilot_enabling=False
        cls.w.whisper_path.setText(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.w.copilot_saved=None;cls.w.open_capture=False;cls.w.recorder=FakeRecorder()
        cls.w.close();cls.app.processEvents()
        cls.data.stop();cls.tmp.cleanup()

    def setUp(self):
        w=self.w
        w.copilot_saved=[False]*4
        w.background_wake_deadline=w.conversation_deadline=time.monotonic()+600
        w.recorder=FakeRecorder();w.open_capture=False;w.open_heard=False;w.voice_worker=None;w.voice_trace=None
        w.background_capture=False;w.background_origin=None;w.background_pending=None;w.followup_pending=False
        w.listen_mode.setCurrentIndex(w.listen_mode.findData('always'))

    def tearDown(self):
        self.w.timer.stop();self.w.endpoint_timer.stop();self.w.conversation_timer.stop()

    def test_setting_is_shown_and_defaults_to_always(self):
        self.assertEqual(self.w.listen_mode.currentData(),'always')

    def test_copilot_opens_the_microphone_without_wake_word(self):
        w=self.w
        with patch.object(w,'arm_wake') as wake:
            w.conversation_tick()
        wake.assert_not_called()
        self.assertTrue(w.open_capture);self.assertIsNotNone(w.recorder.stream)
        self.assertIsNotNone(w.recorder.endpointer);self.assertEqual(w.recorder.endpointer.no_speech_frames*FRAME*1000//RATE,open_mic.NO_SPEECH_MS-open_mic.NO_SPEECH_MS%30)
        self.assertTrue(w.voice_status.text().startswith('Listening.'));self.assertNotIn('wake word',w.voice_status.text())
        # Waiting for speech does not count as a capture: alerts, questions and jobs may still go ahead.
        self.assertTrue(w.open_listening_only());self.assertTrue(w.wake_listening_only());self.assertFalse(w.capturing())

    def test_wake_mode_keeps_the_wake_phrase(self):
        w=self.w
        w.listen_mode.setCurrentIndex(w.listen_mode.findData('wake'))
        with patch.object(w,'arm_wake') as wake:
            w.conversation_tick()
        wake.assert_called_once();self.assertFalse(w.open_capture)

    def test_waiting_for_speech_is_not_busy(self):
        # Owner's 0.9.6 self-test report warned about a microphone recording while co-pilot mode only waited for speech.
        from sc_copilot.self_test_qt import busy_operations
        w=self.w;w.arm_open_listen()
        self.assertNotIn('microphone recording',busy_operations(w));self.assertFalse(w.voice_in_use())
        with patch('sc_copilot.editor_qt.LoadoutEditor') as editor:w.open_loadout_editor()
        editor.assert_called_once()
        w.recorder.endpointer.feed(quiet(1000)+tone(1200))
        self.assertIn('microphone recording',busy_operations(w));self.assertTrue(w.voice_in_use())
        with patch('sc_copilot.editor_qt.LoadoutEditor') as editor:w.open_loadout_editor()
        editor.assert_not_called()

    def test_training_and_vocabulary_work_while_copilot_waits_for_speech(self):
        w=self.w;w.arm_open_listen();self.assertTrue(w.voice_profile_idle())
        def ask(*_a,**_k):
            self.assertIsNone(w.recorder.stream);w.conversation_tick();w.copilot_tick();self.assertIsNone(w.recorder.stream)   # paused while the dialog is open
            return 'Gladius',True
        with patch.object(self.desktop.QInputDialog,'getText',side_effect=ask) as text,patch.object(w,'run_job') as job:
            w.add_voice_vocabulary();job.assert_called_once()
            with patch.object(self.desktop.QInputDialog,'getItem',return_value=('Gladius',True)):job.call_args.args[1]('["Gladius"]')
        text.assert_called_once();self.assertIn('Gladius',w.voice_terms);w.voice_terms.clear();self.assertEqual(w.listening_hold,0)
        w.conversation_tick();self.assertTrue(w.open_listening_only())                                          # listening resumes
        w.start_voice_training();self.assertIsNotNone(w.training_reference);self.assertTrue(w.capturing())
        self.assertFalse(w.voice_profile_idle());w.copilot_tick();self.assertIsNotNone(w.training_reference)       # co-pilot mode leaves the trial alone
        w.cancel_voice_training();self.assertIsNone(w.training_reference)

    def test_scheduled_checks_run_while_copilot_waits_but_not_in_a_fight(self):
        w=self.w;w.arm_open_listen();w.live_worker=object()
        try:
            with patch.object(w,'isVisible',return_value=True):
                self.assertFalse(w.idle_for_maintenance());self.assertTrue(w.idle_for_checks())
                w.coach.tracker.update({'ship_class':'AEGS_Gladius','warning_hit':'ANNUNCIATOR_STATE_MAJOR_ON'},1);self.assertFalse(w.idle_for_checks())
                w.coach.tracker.reset();self.assertTrue(w.idle_for_checks())
                w.recorder.endpointer.feed(quiet(1000)+tone(1200));self.assertFalse(w.idle_for_checks())
        finally:w.live_worker=None

    def test_quiet_cycle_is_not_transcribed(self):
        w=self.w
        w.arm_open_listen();w.recorder.pcm=quiet(15000);w.recorder.endpointer.feed(w.recorder.pcm)
        with patch.object(self.desktop,'Worker') as worker:
            w.finish_recording()
        worker.assert_not_called()
        self.assertFalse(w.open_capture);self.assertIsNone(w.recorder.stream);self.assertIsNone(w.voice_worker)
        self.assertFalse(w.background_capture)

    def test_speech_is_handled_like_words_after_the_wake_word(self):
        w=self.w
        w.arm_open_listen();w.recorder.pcm=quiet(2000)+tone(1200)+quiet(900);w.recorder.endpointer.feed(w.recorder.pcm)
        self.assertFalse(w.open_listening_only());self.assertTrue(w.capturing())   # someone is talking: nothing interrupts
        with patch.object(self.desktop,'Worker') as worker:
            w.finish_recording()
        worker.assert_called_once();w.voice_worker=None
        self.assertTrue(w.background_capture);self.assertEqual(w.background_origin,'wake');self.assertTrue(w.open_heard)
        w.transcription_generation=w.transcript_gate.generation
        w.transcript(json.dumps({'text':'Status report.','warnings':[]}))
        self.assertEqual(w.background_pending,('Status report.','wake'))
        self.assertIn('Command recognized',w.voice_status.text())

    def test_other_talk_is_ignored_quietly(self):
        w=self.w
        before=w.output.toPlainText()
        w.background_capture=True;w.background_origin='wake';w.open_heard=True
        w.transcription_generation=w.transcript_gate.generation
        with patch.object(w,'ask_to_clarify') as clarify:
            w.transcript(json.dumps({'text':'I like pizza','warnings':[]}))
        clarify.assert_not_called()
        self.assertIsNone(w.background_pending);self.assertEqual(w.output.toPlainText(),before)
        self.assertIn('Voice not sent',w.voice_status.text())
        # Uncertain speech still never reaches a game action.
        w.background_capture=True;w.background_origin='wake';w.open_heard=True
        w.transcription_generation=w.transcript_gate.generation
        w.transcript(json.dumps({'text':'landing gear down','warnings':['low confidence']}))
        self.assertIsNone(w.background_pending)

    def hear(self,text,warnings=(),origin='wake'):
        w=self.w;w.background_capture=True;w.background_origin=origin;w.open_heard=origin=='wake'
        w.transcription_generation=w.transcript_gate.generation
        w.transcript(json.dumps({'text':text,'warnings':list(warnings)}))
        return w.background_pending

    def test_contracted_question_is_answered(self):
        # Owner report 2026-12-21: "What's the lore on Stanton?" was heard, then nothing happened.
        for text in ("What's the lore on Stanton?",'Whats the lore on Stanton?','Tell me about Stanton.','Lore on Stanton.'):
            self.w.background_pending=None
            self.assertEqual(self.hear(text),(text,'wake'),text)

    def test_reason_stays_visible_while_listening(self):
        w=self.w;self.assertIsNone(self.hear('I like pizza'))
        w.arm_open_listen()
        self.assertIn('Last heard "I like pizza": not sent',w.voice_status.text())

    def test_unclear_question_asks_back(self):
        w=self.w
        with patch.object(w,'ask_to_clarify') as clarify:
            self.assertIsNone(self.hear("What's the lore on Stanton?",['low token likelihood']))
        clarify.assert_called_once()

    def test_command_during_the_follow_up_window_is_accepted(self):
        self.assertEqual(self.hear('Status report.',origin='followup'),('Status report.','wake'))

    def test_paused_listening_says_why(self):
        w=self.w;w.question.setText('half a question')
        try:
            w.conversation_tick();self.assertFalse(w.open_capture);self.assertIn('draft in the question box',w.voice_status.text())
        finally:w.question.clear()

    def test_background_level_carries_over_quiet_cycles_only(self):
        w=self.w;w.arm_open_listen();w.recorder.endpointer.feed(tone(open_mic.NO_SPEECH_MS+100,300));floor=w.recorder.endpointer.floor
        w.finish_recording();self.assertEqual(w.open_floor,floor);self.assertGreater(floor,100)
        w.arm_open_listen();self.assertEqual(w.recorder.endpointer.floor,floor)
        w.recorder.endpointer.feed(tone(1200)+quiet(900));self.assertTrue(w.recorder.endpointer.started)   # speech right at the start still counts
        with patch.object(self.desktop,'Worker'):w.finish_recording()
        w.voice_worker=None;self.assertIsNone(w.open_floor)

    def test_speaking_pauses_a_waiting_microphone(self):
        w=self.w
        w.show();w.arm_open_listen()
        self.assertTrue(w.can_speak_notice())
        w.stop_wake()
        self.assertFalse(w.open_capture);self.assertIsNone(w.recorder.stream)

    def test_long_talk_stops_at_the_command_limit(self):
        w=self.w
        w.arm_open_listen();w.recorder.endpointer.feed(quiet(500)+tone(open_mic.MAX_SPEECH_MS+200))
        with patch.object(w,'finish_recording') as finish:
            w.check_endpoint()
        finish.assert_called_once()


if __name__=='__main__':unittest.main()
