"""Co-pilot wake path, spoken alerts and the auto-loaded action list (play-test P04, P12, P15, P16, P33 to P36).

Qt logic only: no microphone, speaker, game or model is used, so this does not stand in for live acceptance.
"""
import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch


def recognized(text, warnings=()):
    return json.dumps({'text': text, 'warnings': list(warnings)})


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class CopilotWakePathTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.desktop = desktop
        self.app = QApplication.instance() or QApplication([])
        self.tmp = tempfile.TemporaryDirectory()
        self.data = patch.object(desktop, 'DATA', Path(self.tmp.name)); self.data.start()
        self.w = desktop.Window()
        self.w.copilot_saved = [False] * 4          # co-pilot mode on, without its timers or dialogs
        self.w.copilot_enabling = True
        self.w.tray_wake.setChecked(True); self.w.followup_voice.setChecked(True); self.w.speak_alerts.setChecked(True)
        self.w.copilot_enabling = False
        self.w.background_wake_deadline = self.w.conversation_deadline = time.monotonic() + 600

    def tearDown(self):
        self.w.copilot_saved = None
        self.w.close(); self.app.processEvents()
        self.data.stop(); self.tmp.cleanup()

    def hear(self, text, warnings=()):
        w = self.w
        w.transcription_generation = w.transcript_gate.generation
        w.background_capture = True; w.background_origin = 'wake'; w.wake_capture = True
        w.transcript(recognized(text, warnings))

    def test_copilot_phrases_after_the_wake_word_are_answered(self):
        w = self.w
        for text in ('Status report.', 'Tell me a rumor about Lorville.', 'Session recap', 'Turn on the lights.'):
            with self.subTest(text=text):
                w.background_pending = None
                self.hear(text)
                self.assertEqual(w.background_pending, (text, 'wake'))
        # Without the game's action list, a plain-language action gets a spoken reason instead of silence.
        w.background_pending = None
        with patch.object(w, 'speak') as spoken:
            w.submit_background_voice('turn on the lights', origin='wake')
        self.assertIn('do not have the game action list yet', spoken.call_args[0][0])
        self.assertIn('Nothing was sent', w.output.toPlainText())

    def test_flight_and_doors_through_open_mic(self):
        from sc_copilot.official_telemetry import Action
        w=self.w
        w.action_catalog=tuple(Action(n,'vehicle',False) for n in ('v_flightready','v_power_set_on','v_close_all_doors','v_toggle_all_doors',
                        'v_lights','v_lights_on','v_lights_off','v_light_amplification_on','v_light_amplification_off'))
        w.telemetry_passphrase='test'
        for text,name in [('Flight ready.','v_flightready'),('Flight-ready!','v_flightready'),('Flight, ready.','v_flightready'),('Flightready','v_flightready'),
                          ('Flight systems ready','v_flightready'),('FLT systems ready','v_flightready'),
                          ('Lights on.','v_lights_on'),('Turn on the lights.','v_lights_on'),('Lights off','v_lights_off'),
                          ('Turn LAMP on','v_light_amplification_on'),('Enable night vision','v_light_amplification_on'),
                          ('Night vision on','v_light_amplification_on'),('Night vision off','v_light_amplification_off'),
                          ('Close rear ramp','v_close_all_doors'),('Close ramp','v_close_all_doors'),('Close the ramp','v_close_all_doors'),
                          ('Close exterior doors.','v_close_all_doors'),('close terior doors','v_close_all_doors')]:
            with self.subTest(text=text),patch.object(w,'speak'),patch.object(w,'propose_chat_action',return_value='test') as proposal:
                w.open_heard=True
                w.background_pending=None
                self.hear(text)
                self.assertIsNotNone(w.background_pending)
                heard,origin=w.background_pending
                w.submit_background_voice(heard,origin=origin)
                proposal.assert_called_once()
                self.assertEqual(proposal.call_args.args[0].name,name)

    def test_action_feedback_observes_only_the_same_live_ship(self):
        w=self.w
        state=w.live_state
        frame={'ship_class':'Example','power_engines':False}
        with patch.object(w,'live_stop',MagicMock()) as stop,patch.object(state,'snapshot') as snapshot,patch.object(w,'action_notice') as notice:
            stop.is_set.return_value=False
            snapshot.return_value=('Receiving frames',frame,False)
            w.check_action_state('v_flightready',state,'Example')
            snapshot.return_value=('Receiving frames',frame,True)
            w.check_action_state('v_flightready',state,'Different')
            notice.assert_not_called()
            w.check_action_state('v_flightready',state,'Example')
            notice.assert_called_once()
            self.assertIn('engines',notice.call_args.args[0])

    def test_direct_countermeasure_is_consumed_only_once(self):
        w=self.w
        self.assertFalse(w.counter_keys.keys)
        w.counter_keys.keys={'noise':'J'}
        w.action_confirm.setCurrentIndex(w.action_confirm.findData('risky'))
        with patch.object(w,'live_stop',MagicMock()) as stop,patch.object(w.live_state,'snapshot',return_value=('Receiving frames',{'ship_class':'Example'},True)),patch('sc_copilot.countermeasure_keys.send',return_value='') as tap:
            stop.is_set.return_value=False
            self.hear('release chaff',['uncertain'])
            self.hear('switch to noise')
            tap.assert_not_called()
            self.hear('deploy countermeasure')
            tap.assert_called_once_with('J')
            self.assertIsNone(w.background_pending)

    def test_dropped_speech_says_why_in_the_output(self):
        w = self.w
        self.hear('I like pizza')
        self.assertIsNone(w.background_pending)
        self.assertIn('Heard "I like pizza" but did not send it: it is not a question or a co-pilot command', w.output.toPlainText())
        self.hear('confirm action', ('low confidence',))
        self.assertIsNone(w.background_pending)
        self.assertIn('recognition was uncertain (low confidence)', w.output.toPlainText())
        self.hear('')
        self.assertIn('no question followed', w.output.toPlainText())

    def test_alerts_speak_while_copilot_only_listens_for_the_wake_phrase(self):
        w = self.w
        w.show(); w.wake_armed = True; w.wake_capture = False       # listener waiting for the phrase
        self.assertTrue(w.wake_listening_only())
        self.assertTrue(w.can_speak_notice())
        # Speaking pauses that listener first, so speech and microphone never overlap.
        with patch.object(w, 'stop_wake', return_value=True) as stopped, patch.object(self.desktop, 'speech_command', side_effect=RuntimeError('no speech here')):
            w.speak('Shields low')
        stopped.assert_called()
        # A real capture or pending follow-up still holds alerts back.
        w.notice_speech_gate.next_allowed = None
        w.followup_pending = True
        self.assertFalse(w.can_speak_notice())
        w.followup_pending = False
        w.wake_capture = True
        self.assertFalse(w.wake_listening_only())
        # Outside co-pilot mode the hands-free window keeps holding alerts back, as before.
        w.wake_capture = False; w.wake_armed = False; w.copilot_saved = None
        w.notice_speech_gate.next_allowed = None
        self.assertFalse(w.can_speak_notice())

    def test_cut_off_speech_is_not_reported_as_a_device_failure(self):
        from PySide6.QtCore import QProcess
        w = self.w
        w.voice_status.setText('')
        w.speech_cancelled = True
        w.speech_error(); w.speech_finished(1, QProcess.ExitStatus.CrashExit)
        self.assertNotIn('failed', w.voice_status.text().lower())
        w.speech_finished(1, QProcess.ExitStatus.NormalExit)
        self.assertIn('Speech failed', w.voice_status.text())

    def test_action_list_loads_once_when_frames_arrive(self):
        from sc_copilot.official_telemetry import Action
        w = self.w
        catalog = (Action('v_toggle_landing_system', 'vehicle', False),)
        w.telemetry_passphrase = 'secret'
        with patch.object(w.live_state, 'snapshot', return_value=('Connecting', {}, False)), patch.object(w, 'start_action_worker') as start:
            w.auto_list_actions(); start.assert_not_called()
        with patch.object(w.live_state, 'snapshot', return_value=('Receiving frames', {}, True)), \
             patch('sc_copilot.official_telemetry.list_actions', return_value=catalog) as listed, \
             patch.object(w, 'start_action_worker') as start:
            w.auto_list_actions()
            work = start.call_args[0][0]; self.assertEqual(start.call_args[1], {'switch': False})
            self.assertIn('Game actions ready: 1', work())
            listed.assert_called_once_with('secret')
            self.assertEqual(w.action_catalog, catalog)
            w.action_catalog = (); w.auto_list_actions()   # tried once this connection
            start.assert_called_once()

    def test_saved_passphrase_is_used_and_a_rejected_one_is_forgotten(self):
        w = self.w
        with patch('sc_copilot.passphrase_store.load', return_value='stored-pass'), patch.object(self.desktop.QInputDialog, 'getText') as dialog:
            self.assertEqual(w.ask_telemetry_passphrase(), 'stored-pass'); dialog.assert_not_called()
        w.telemetry_passphrase = None
        with patch('sc_copilot.passphrase_store.load', return_value=None), patch('sc_copilot.passphrase_store.save') as saved, \
             patch.object(self.desktop.QInputDialog, 'getText', return_value=('typed-pass', True)):
            self.assertEqual(w.ask_telemetry_passphrase(), 'typed-pass')
        saved.assert_called_once(); self.assertEqual(saved.call_args[0][1], 'typed-pass')
        with patch('sc_copilot.passphrase_store.forget') as forgot:
            w.telemetry_finished('The game rejected the passphrase.')
        forgot.assert_called_once(); self.assertIsNone(w.telemetry_passphrase)

    def test_rejected_passphrase_asks_for_the_new_one(self):
        w = self.w
        class Done:
            def isRunning(self): return False
            def deleteLater(self): pass
        w.live_worker = Done(); w.live_stop = None
        w.telemetry_failure = 'The game rejected the passphrase, or it was regenerated.'
        with patch.object(self.desktop.QTimer, 'singleShot', side_effect=lambda ms, fn: fn()), \
             patch.object(w, 'start_live_telemetry') as start:
            w.refresh_live_status()
        start.assert_called_once(); self.assertIn('rejected the saved passphrase', start.call_args[0][0])
        self.assertIsNone(w.live_worker)
        # A normal end (game closed, no rejection) does not ask.
        w.live_worker = Done(); w.telemetry_failure = None
        with patch.object(w, 'start_live_telemetry') as start:
            w.refresh_live_status()
        start.assert_not_called()

    def test_empty_action_list_explains_itself(self):
        from sc_copilot.game_actions import parse
        kind, message = parse('/action v_toggle_landing_system', (), {})
        self.assertEqual(kind, 'refuse'); self.assertIn('no game action list yet', message)


if __name__ == '__main__':
    unittest.main()
