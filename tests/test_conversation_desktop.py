"""Conversation layer wired into the Qt window: notes, undo, multi-part commands, clarification and recap.

Qt logic only: no microphone, speaker, game or model is used, so this does not stand in for live acceptance.
"""
import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch


def recognized(text, warnings=()):
    return json.dumps({'text': text, 'warnings': list(warnings)})


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class ConversationDesktopTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        from sc_copilot.official_telemetry import Action
        self.desktop = desktop
        self.app = QApplication.instance() or QApplication([])
        self.tmp = tempfile.TemporaryDirectory()
        self.data = patch.object(desktop, 'DATA', Path(self.tmp.name)); self.data.start()
        self.w = desktop.Window()
        self.w.copilot_saved = [False] * 4
        self.w.copilot_enabling = True
        self.w.tray_wake.setChecked(True); self.w.followup_voice.setChecked(True)
        self.w.copilot_enabling = False
        self.w.background_wake_deadline = self.w.conversation_deadline = time.monotonic() + 600
        self.w.action_catalog = tuple(Action(n, 'c', False) for n in (
            'v_power_on', 'v_power_off', 'v_toggle_scm_mode', 'v_power_toggle_shields', 'v_self_destruct', 'v_lights'))
        self.w.telemetry_passphrase = 'test-passphrase'
        self.w.callsign.setText('Vega')
        self.sent = []
        def trigger(passphrase, action, hold):
            self.sent.append(action); return 'OK', 'sent'
        self.trigger = patch('sc_copilot.official_telemetry.trigger', side_effect=trigger); self.trigger.start()

    def tearDown(self):
        self.trigger.stop()
        self.w.copilot_saved = None
        if self.w.action_worker is not None: self.w.action_worker.wait(3000)
        self.w.close(); self.app.processEvents()
        self.data.stop(); self.tmp.cleanup()

    def wait_for_actions(self):
        worker = self.w.action_worker
        if worker is not None: worker.wait(3000)
        self.app.processEvents()

    def test_confirm_says_what_really_happened(self):
        w = self.w
        self.assertIn('No pending game action', w.game_action_command('confirm action', 'voice'))
        w.game_action_command('/action v_self_destruct', 'voice'); w.action_gate.clock = lambda: time.monotonic() + 60
        reply = w.game_action_command('confirm action', 'voice')
        self.assertIn('expired', reply); self.assertNotIn('Confirmed', reply); self.assertEqual(self.sent, [])
        w.action_gate.clock = time.monotonic
        w.game_action_command('/action v_self_destruct', 'voice')
        self.assertIn('Confirmed', w.game_action_command('confirm action', 'voice'))
        self.wait_for_actions(); self.assertEqual(self.sent, ['v_self_destruct'])

    def test_binding_a_phrase_says_whether_it_asks_first(self):
        w = self.w
        for action, words in (('v_lights', 'at once'), ('v_self_destruct', 'undone')):
            with patch.object(self.desktop.QInputDialog, 'getItem', return_value=(action, True)), \
                 patch.object(self.desktop.QInputDialog, 'getText', return_value=('do the thing', True)), \
                 patch('sc_copilot.game_actions.save_bindings'):
                w.bind_game_action()
            self.assertIn(words, w.output.toPlainText().splitlines()[-1])

    def test_uncaught_errors_reach_the_player_once_without_details(self):
        import sys, threading
        saved = sys.excepthook, threading.excepthook
        try:
            self.desktop.show_uncaught_errors(self.w)
            with patch('sys.stderr', None):
                for _ in range(3): sys.excepthook(ValueError, ValueError('C:/Users/someone'), None)
            self.app.processEvents()
        finally: sys.excepthook, threading.excepthook = saved
        text = self.w.output.toPlainText()
        self.assertEqual(text.count('Something went wrong inside Nexus (ValueError)'), 1); self.assertNotIn('someone', text)

    def test_telemetry_that_ends_by_itself_is_explained(self):
        w = self.w
        w.telemetry_finished('Telemetry stopped.'); self.assertFalse(getattr(w, 'telemetry_failure', None))
        w.telemetry_finished('Operation failed: RuntimeError'); self.assertIn('stopped by itself', w.telemetry_failure)

    def test_locked_settings_are_not_overwritten_with_defaults(self):
        w = self.w; w.settings_problem = 'locked'; before = w.settings_path.read_bytes(); w.volume.setValue(7)
        self.assertTrue(w.show_settings_problem()); self.assertIn('Another program', w.output.toPlainText())
        w.save_settings(); self.assertEqual(w.settings_path.read_bytes(), before)

    def test_only_one_nexus_per_data_folder(self):
        first = self.desktop.only_instance(); self.assertIsNotNone(first)
        self.assertIsNone(self.desktop.only_instance()); first.unlock()
        again = self.desktop.only_instance(); self.assertIsNotNone(again)
        host = (Path(self.tmp.name)/'nexus.lock').read_text().splitlines()[2]; again.unlock()   # as Qt writes it
        # a lock left behind by a crash (its process is gone) is taken over
        (Path(self.tmp.name)/'nexus.lock').write_text(f'999999999\nnexus\n{host}\n')
        after = self.desktop.only_instance(); self.assertIsNotNone(after); after.unlock()

    def test_multi_part_voice_command_sends_each_action_once(self):
        w = self.w
        with patch.object(w, 'speak') as spoken:
            w.submit_background_voice('switch to SCM mode and put all the power into shields', origin='wake')
        self.wait_for_actions()
        self.assertEqual(self.sent, ['v_toggle_scm_mode', 'v_power_toggle_shields'])
        self.assertTrue(spoken.call_args[0][0].startswith('Switching between SCM and NAV mode and toggling shield power'))
        self.assertEqual([name for _, name, _ in w.session_memory.actions], ['v_toggle_scm_mode', 'v_power_toggle_shields'])

    def test_chain_rejection_reserves_nothing(self):
        w = self.w
        a, b = w.action_catalog[:2]
        w.action_gate.clock = lambda: 100
        self.assertIn('Nothing sent', w.send_chain([a, a], 'voice'))
        self.assertFalse(w.action_gate.sent)
        w.action_gate.sent.extend([95] * 9)
        self.assertIn('Nothing sent', w.send_chain([a, b], 'voice'))
        self.assertEqual(len(w.action_gate.sent), 9)
        self.assertFalse(w.action_gate.last)
        self.assertIsNone(w.action_worker)
        self.assertEqual(self.sent, [])

    def test_chain_stops_at_first_refusal_and_remembers_only_confirmed_steps(self):
        w = self.w
        a, b, c = w.action_catalog[:3]
        with patch('sc_copilot.official_telemetry.trigger', side_effect=[('OK','Sent.'),('MAP_INACTIVE','Unavailable.')]) as send:
            w.send_chain([a,b,c], 'voice')
            self.wait_for_actions()
        self.assertEqual(send.call_count, 2)
        self.assertIn('Not sent: '+c.name, w.output.toPlainText())
        self.assertEqual([name for _, name, _ in w.session_memory.actions], [a.name])

    def test_chain_stops_on_lost_response(self):
        w = self.w
        with patch('sc_copilot.official_telemetry.trigger', side_effect=TimeoutError) as send:
            w.send_chain(w.action_catalog[:2], 'typed')
            self.wait_for_actions()
        send.assert_called_once()
        self.assertIn('No confirmation', w.output.toPlainText())
        self.assertFalse(w.session_memory.actions)

    def test_power_plan_by_voice_and_yes_to_a_power_tip(self):
        from sc_copilot.official_telemetry import Action
        w = self.w
        w.action_catalog = w.action_catalog + tuple(Action(n, 'c', False) for n in (
            'v_power_set_weapons_on', 'v_power_set_weapons_off', 'v_master_mode_set_scm'))
        values = {'landed': False, 'master_mode': 'VEHICLE_MASTER_MODE_NAVIGATION', 'power_weapons': False,
                  'power_shield_generators': True}
        with patch.object(w.live_state, 'snapshot', return_value=('Receiving frames', values, True)), patch.object(w, 'speak'):
            w.submit_background_voice('combat power', origin='wake')
            self.wait_for_actions()
            self.assertEqual(self.sent, ['v_master_mode_set_scm', 'v_power_set_weapons_on'])
            # A travel tip is shown; "yes" within 30 s runs the plan, nothing is sent before that.
            values.update(master_mode='VEHICLE_MASTER_MODE_NAVIGATION', power_weapons=True, qt_state='aligning')
            self.sent.clear(); w.anticipator.level = 'normal'
            w.proactive_tick(speak=False)
            self.assertIn('Say yes', w.output.toPlainText()); self.assertEqual(self.sent, [])
            w.submit_background_voice('yes', origin='wake')
            self.wait_for_actions()
        self.assertEqual(self.sent, ['v_power_set_weapons_off'])

    def test_self_destruct_never_rides_in_a_chain(self):
        w = self.w
        reply = w.send_chain([a for a in w.action_catalog if a.name in ('v_lights', 'v_self_destruct')], 'voice')
        self.assertIn('Nothing sent', reply)
        self.wait_for_actions()
        self.assertEqual(self.sent, [])

    def test_undo_reverses_the_last_action(self):
        w = self.w
        with patch.object(w, 'speak'):
            w.submit_background_voice('turn off the power', origin='wake')
            self.wait_for_actions()
            w.submit_background_voice('undo that', origin='wake')
            self.wait_for_actions()
        self.assertEqual(self.sent, ['v_power_off', 'v_power_on'])

    def test_notes_reach_the_model_and_private_mode_forgets(self):
        w = self.w
        w.question.setText('I just bought an ATLS for 75,600'); w.ask()
        self.assertIn('75,600 aUEC', w.output.toPlainText())
        self.assertIn('atls for 75,600 aUEC', w.session_notes())
        w.private_conversation.setChecked(True)
        self.assertEqual(w.session_notes(), '')
        self.assertEqual(w.session_memory.purchases, [])

    def test_unclear_wake_speech_is_answered_out_loud(self):
        w = self.w
        with patch.object(w, 'speak') as spoken:
            w.transcription_generation = w.transcript_gate.generation
            w.background_capture = True; w.background_origin = 'wake'; w.wake_capture = True
            w.transcript(recognized('melvet'))
        self.assertIn('say it again', spoken.call_args[0][0].lower())
        self.assertEqual(w.session_memory.misheard, 1)

    def test_good_night_recap_uses_the_callsign(self):
        w = self.w
        w.persona.setCurrentText('balanced')
        w.session_memory.record_action('v_lights', 'voice')
        with patch.object(w, 'speak') as spoken:
            w.submit_background_voice('good night', origin='wake')
        self.assertEqual(spoken.call_args[0][0], 'Good night, Vega. Tonight: 1 game action sent.')

    def test_finished_contract_is_logged_and_good_night_reads_the_night(self):
        w = self.w
        w.persona.setCurrentText('balanced')
        with patch.object(w, 'speak') as spoken:
            w.submit_background_voice('I just finished the bounty contract for 25k', origin='wake')
            self.assertIn('Logged the bounty contract as finished for 25,000 aUEC', spoken.call_args[0][0])
            self.assertEqual(w.session_tracker.current().reported, [{'title': 'bounty contract', 'payout': 25000}])
            w.submit_background_voice('how many contracts have I finished tonight', origin='wake')
            self.assertIn('1 you told me about: bounty contract', spoken.call_args[0][0])
            w.submit_background_voice('good night', origin='wake')
            self.assertIn('Good night, Vega.', spoken.call_args[0][0])
            self.assertIn('1 contract finished, counting the ones you told me about', spoken.call_args[0][0])
        self.assertIn('You said you finished: 1', w.output.toPlainText())
        from sc_copilot import session_log
        self.assertEqual(session_log.shown(Path(self.tmp.name) / 'session_log.json'), session_log.night_of(time.time()))

    def test_private_mode_does_not_log_a_finished_contract(self):
        w = self.w
        w.private_conversation.setChecked(True)
        w.question.setText('I finished the bounty contract'); w.ask()
        self.assertIn("Private mode is on, so I won't log it", w.output.toPlainText())
        self.assertIsNone(w.session_tracker.current())

    def test_last_night_summary_shown_once_at_launch(self):
        from sc_copilot import session_log
        path = Path(self.tmp.name) / 'session_log.json'
        yesterday = time.time() - 86400
        session_log.save([session_log.Session(yesterday, yesterday + 3600, 3600.0, 1000, 6000, 5000, 0)], path)
        self.assertTrue(self.w.show_last_night())
        self.assertIn("Last night's summary", self.w.output.toPlainText())
        self.assertFalse(self.w.show_last_night())

    def test_calendar_at_launch_and_player_deals(self):
        from datetime import date, timedelta
        from sc_copilot import event_calendar, player_market
        w = self.w
        soon = date.today() + timedelta(days=2)
        event_calendar.command(w.kb, '/event-set', ['Org Race Night', str(soon), str(soon)])
        self.assertTrue(w.show_calendar())
        self.assertIn('Org Race Night', w.output.toPlainText())
        self.assertNotIn('Org Race Night', event_calendar.notice(w.kb) or '')
        w.private_conversation.setChecked(True)
        self.assertIn('Private mode is on', w.copilot_route('I sold a P4-AR to a player for 12k')[1])
        self.assertIn('No player deals saved', player_market.command(w.kb, '/deals', []))
        w.private_conversation.setChecked(False)
        self.assertIn('12,000', w.copilot_route('I sold a P4-AR to a player for 12k')[1])
        self.assertIn('P4-AR', player_market.command(w.kb, '/deals', []))
        self.assertIn("isn't in the game yet", w.copilot_route('can I build a base yet?', 'voice')[1])
        self.assertIn('no org operation', w.copilot_route('when is our next op', 'voice')[1])

    def test_day_and_night_from_a_reported_sunset(self):
        w = self.w
        self.assertIn("don't know yet", w.copilot_route('is it night at Lorville?')[1])
        w.private_conversation.setChecked(True)
        self.assertIn('Private mode is on', w.copilot_route('the sun is setting at Lorville')[1])
        w.private_conversation.setChecked(False)
        self.assertIn("don't know yet", w.copilot_route('is it night at Lorville?')[1])
        self.assertIn('Got it: sunset', w.copilot_route('the sun is setting at Lorville', 'voice')[1])
        self.assertIn('Sunrise at Lorville is in about 1 hour', w.copilot_route('when is sunrise at Lorville?', 'voice')[1])

if __name__ == '__main__': unittest.main()
