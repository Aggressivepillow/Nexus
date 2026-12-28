"""Owner requests 2026-12-20: wake phrase "copilot", automatic knowledge sync on by default (and able to run while
co-pilot mode or telemetry is active), telemetry reconnecting at launch with the stored passphrase, and "no changes"
messages that name the Wiki version compared.

Qt logic only with fakes: no network, game, microphone or Wiki is used, so this does not stand in for live acceptance.
"""
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import settings as cfg
from sc_copilot import knowledge_autoupdate as auto


class SettingsDefaultTests(unittest.TestCase):
    def test_wake_phrase_defaults_to_copilot(self):
        self.assertEqual(cfg.DEFAULTS['wake_phrase'], 'copilot')
        self.assertEqual(cfg.validate({})['wake_phrase'], 'copilot')
        self.assertTrue(cfg.DEFAULTS['telemetry_on_launch'])

    def test_old_default_moves_once_and_a_chosen_phrase_is_kept(self):
        self.assertEqual(cfg.validate({'wake_phrase': 'hey copilot'})['wake_phrase'], 'copilot')
        self.assertEqual(cfg.validate({'wake_phrase': ' Hey Copilot '})['wake_phrase'], 'copilot')
        # Saved after the change (marker present): the player chose "hey copilot" again, keep it.
        self.assertEqual(cfg.validate({'wake_phrase': 'hey copilot', 'wake_copilot_applied': True})['wake_phrase'], 'hey copilot')
        self.assertEqual(cfg.validate({'wake_phrase': 'hello nexus'})['wake_phrase'], 'hello nexus')

    def test_saved_file_round_trip_keeps_marker(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'settings.json'
            cfg.save(path, {'wake_phrase': 'hey copilot', 'wake_copilot_applied': True})
            self.assertEqual(cfg.load(path)['wake_phrase'], 'hey copilot')
            cfg.save(path, {'wake_phrase': 'hey copilot'})        # file from an older build: migrates on load
            self.assertEqual(cfg.load(path)['wake_phrase'], 'copilot')


class MessageTests(unittest.TestCase):
    def test_current_summary_names_the_wiki_version(self):
        text = auto.summary(dict(state='current', version='4.10.3-LIVE.1', report=''))
        self.assertIn('4.10.3-LIVE.1', text); self.assertIn('newest version the Wiki', text)

    def test_automatic_refresh_no_change_names_the_version(self):
        from sc_copilot import automatic_refresh
        with tempfile.TemporaryDirectory() as d:
            kb = type('KB', (), {'path': Path(d) / 'kb.sqlite'})()
            text = automatic_refresh.run(kb, 'ships', '4.10.3-LIVE.1', exporter=lambda *a: 'none')
        self.assertIn('no changes', text); self.assertIn('Star Citizen Wiki data for 4.10.3-LIVE.1', text)


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class WindowDefaultTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.desktop = desktop
        self.app = QApplication.instance() or QApplication([])
        self.tmp = tempfile.TemporaryDirectory()
        self.data = patch.object(desktop, 'DATA', Path(self.tmp.name)); self.data.start()

    def tearDown(self):
        self.data.stop(); self.tmp.cleanup()

    def window(self):
        w = self.desktop.Window(); self.addCleanup(lambda: (w.close(), self.app.processEvents()))
        return w

    def test_sync_on_by_default_old_no_turns_on_once_and_disable_is_kept(self):
        from PySide6.QtCore import QSettings
        old = QSettings(str(Path(self.tmp.name) / 'knowledge-sync.ini'), QSettings.Format.IniFormat)
        old.setValue('enabled', 'no'); old.sync(); del old
        w = self.window()
        self.assertTrue(w.sync_enabled()); self.assertTrue(w.knowledge_sync_timer.isActive())
        w.disable_knowledge_sync(); w.close(); self.app.processEvents()
        w2 = self.window()
        self.assertFalse(w2.sync_enabled()); self.assertFalse(w2.knowledge_sync_timer.isActive())

    def test_sync_target_runs_on_own_worker_while_copilot_listens(self):
        w = self.window()
        w.conversation_deadline = time.monotonic() + 600; w.wake_armed = True   # co-pilot listening
        self.assertFalse(w.idle_for_maintenance())
        calls = []
        def fake_step(kb, target, market_cursor=0, **kw):
            calls.append(target); kw['version_observed']('4.10.3-LIVE.1')
            return f'{target} [4.10.3-LIVE.1]: Automatic refresh [4.10.3-LIVE.1]: no changes.', market_cursor
        with patch('sc_copilot.knowledge_sync.step', fake_step), patch('sc_copilot.refresh_coordination.coordinated', lambda kb, f: f()):
            self.assertTrue(w.knowledge_sync_tick())
            self.assertIsNone(w.worker)                       # buttons and wake are not taken over
            self.assertFalse(w.knowledge_sync_tick())         # one knowledge job at a time
            self.assertTrue(w.knowledge_worker.wait(5000))
            for _ in range(20): self.app.processEvents()
        self.assertEqual(calls, ['ships']); self.assertIsNone(w.knowledge_worker)
        self.assertNotIn('sync cycle', w.diagnostics.toPlainText())
        self.assertEqual(w.knowledge_progress.maximum(), 100)
        self.assertEqual(w.knowledge_sync_settings.value('provider_version'), '4.10.3-LIVE.1')
        self.assertIn('no changes', w.knowledge_sync_settings.value('result/ships'))
        w.wake_armed = False; w.conversation_deadline = 0

    def test_sync_waits_for_a_question(self):
        w = self.window()
        w.worker = object()
        try:
            with patch('sc_copilot.knowledge_sync.step', side_effect=AssertionError('no sync during a question')):
                self.assertFalse(w.knowledge_sync_tick())
        finally:
            w.worker = None

    def test_telemetry_connects_at_launch_and_asks_once_when_nothing_is_stored(self):
        w = self.window()
        self.assertTrue(w.telemetry_launch.isChecked())
        # Nothing stored and the player cancels: no connection, and the chat says where to connect later.
        with patch('sc_copilot.passphrase_store.load', return_value=None), \
             patch.object(self.desktop.QInputDialog, 'getText', return_value=('', False)) as dialog, \
             patch.object(self.desktop, 'Worker') as worker:
            self.assertFalse(w.start_telemetry_on_launch()); dialog.assert_called_once(); worker.assert_not_called()
        self.assertIn('no passphrase given', w.output.toPlainText())
        # Nothing stored and the player pastes one: it is saved and telemetry starts.
        def fake_start(reason=''):
            self.assertEqual(w.ask_telemetry_passphrase(reason), 'typed-pass'); w.live_worker = object()
        with patch('sc_copilot.passphrase_store.load', return_value=None), patch('sc_copilot.passphrase_store.save') as saved, \
             patch.object(self.desktop.QInputDialog, 'getText', return_value=('typed-pass', True)), \
             patch.object(w, 'start_live_telemetry', side_effect=fake_start):
            self.assertTrue(w.start_telemetry_on_launch())
        self.assertEqual(saved.call_args[0][1], 'typed-pass')
        self.assertIn('passphrase saved for next time', w.output.toPlainText())
        w.live_worker = None; w.telemetry_passphrase = None
        def fake_start(reason=''):
            w.live_worker = object()
        with patch('sc_copilot.passphrase_store.load', return_value='stored-pass'), patch.object(w, 'start_live_telemetry', side_effect=fake_start) as start, \
             patch.object(self.desktop.QInputDialog, 'getText', side_effect=AssertionError('never prompts at launch')):
            self.assertTrue(w.start_telemetry_on_launch()); start.assert_called_once()
        w.live_worker = None
        w.telemetry_launch.setChecked(False)
        self.assertFalse(cfg.load(w.settings_path)['telemetry_on_launch'])
        with patch('sc_copilot.passphrase_store.load', return_value='stored-pass'), patch.object(w, 'start_live_telemetry') as start:
            self.assertFalse(w.start_telemetry_on_launch()); start.assert_not_called()


if __name__ == '__main__':
    unittest.main()
