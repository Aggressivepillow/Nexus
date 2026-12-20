import os
import tempfile
import threading
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from sc_copilot.core import Knowledge
from sc_copilot import knowledge_autoupdate as auto
from sc_copilot.bootstrap_knowledge import acquire as real_acquire, TARGETS

DAY = auto.STALE


def seed(kb, categories=auto.CORE):
    with kb.connect() as db:
        db.executemany("INSERT INTO records(category,name,body,source,version) VALUES (?,?,'fixture','test','v1')",
                       [(cat, f'{cat} {i}') for i, cat in enumerate(categories)])


def report(successes, failures, total=len(TARGETS)):
    return f'Knowledge acquisition: v\nCompleted {successes}/{total} targets; {failures} failed or deferred; 0 not attempted.'


class DueTests(unittest.TestCase):
    def test_reasons(self):
        self.assertIn('missing ships', auto.due(['ships'], 'v1', 100, 'v1', 200))
        self.assertIn('Wiki game version v2 (was v1)', auto.due([], 'v2', 100, 'v1', 200))
        self.assertIn('24 hours', auto.due([], 'v1', 100, 'v1', 100 + DAY))
        self.assertIn('24 hours', auto.due([], 'v1', 0, 'v1', 100))           # never recorded
        self.assertIn('24 hours', auto.due([], 'v1', 500, 'v1', 100))         # clock moved back
        self.assertEqual(auto.due([], 'v1', 100, 'v1', 100 + DAY - 1), '')

    def test_completed_parse(self):
        self.assertEqual(auto.completed(report(3, 2, 5)), (3, 5, 2))
        self.assertIsNone(auto.completed('nothing'))


class RunTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.kb = Knowledge(Path(self.folder.name) / 'kb.sqlite')

    def tearDown(self):
        self.folder.cleanup()

    def test_empty_database_downloads_everything(self):
        calls, lines = [], []
        def acquire(kb, *, discover, progress, cancel):
            calls.append(discover()); progress('[1/1] ships: ok'); return report(len(TARGETS), 0)
        result = auto.run(self.kb, last=10**10, last_version='v1', now=10**10, progress=lines.append,
                          discover=lambda: 'v1', acquire=acquire)
        self.assertEqual(calls, ['v1'])
        self.assertEqual(result['state'], 'updated')
        self.assertIn('missing ships, locations, missions', lines[0])
        self.assertTrue(auto.should_record(result))
        self.assertIn('updated to Wiki game version v1', auto.summary(result))

    def test_current_knowledge_is_not_downloaded_again(self):
        seed(self.kb)
        result = auto.run(self.kb, last=1000, last_version='v1', now=2000, discover=lambda: 'v1',
                          acquire=lambda *a, **k: self.fail('no download'))
        self.assertEqual(result['state'], 'current')
        self.assertTrue(auto.should_record(result))
        self.assertIn('up to date', auto.summary(result))

    def test_new_game_version_or_stale_refreshes(self):
        seed(self.kb)
        seen = []
        def acquire(kb, **k):
            seen.append(k['discover']()); return report(len(TARGETS) - 2, 2)
        result = auto.run(self.kb, last=1000, last_version='v1', now=2000, discover=lambda: 'v2', acquire=acquire)
        self.assertEqual((result['state'], seen), ('partial', ['v2']))
        self.assertIn('2 of', auto.summary(result))
        self.assertTrue(auto.should_record(result))
        result = auto.run(self.kb, last=1000, last_version='v2', now=1000 + DAY, discover=lambda: 'v2', acquire=acquire)
        self.assertEqual(len(seen), 2)

    def test_offline_keeps_knowledge_and_retries_next_launch(self):
        seed(self.kb)
        def offline(): raise OSError('fixture')
        result = auto.run(self.kb, discover=offline, acquire=lambda *a, **k: self.fail('no download'))
        self.assertEqual(result['state'], 'failed')
        self.assertFalse(auto.should_record(result))
        self.assertIn('could not reach the Star Citizen Wiki (OSError)', auto.summary(result))
        nothing = auto.run(self.kb, last=0, discover=lambda: 'v1', acquire=lambda kb, **k: report(0, 5))
        self.assertEqual(nothing['state'], 'failed')
        self.assertFalse(auto.should_record(nothing))

    def test_cancel_stops_between_targets_with_real_acquire(self):
        cancel = threading.Event(); done = []
        def updater(kb, target, version):
            done.append(target); cancel.set(); return 'ok'
        acquire = lambda kb, **k: real_acquire(kb, updater=updater, **k)
        result = auto.run(self.kb, cancel=cancel, discover=lambda: 'v1', acquire=acquire)
        self.assertEqual(done, [TARGETS[0]])
        self.assertEqual(result['state'], 'stopped')
        self.assertIn('Stopped before', result['report'])
        self.assertIn('next launch', auto.summary(result))

    def test_deferred_summary(self):
        self.assertIn('deferred', auto.summary(dict(state='deferred', version='', report='Scheduled refresh deferred: x')))


@unittest.skipUnless(find_spec('PySide6'), 'PySide6 is not installed')
class WindowTests(unittest.TestCase):
    def test_launch_update_runs_once_records_and_can_be_turned_off(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop, 'DATA', Path(d)):
            w = desktop.Window()
            self.assertTrue(w.knowledge_launch.isChecked())        # on by default
            calls = []
            def fake_run(kb, *, last, last_version, cancel, progress):
                calls.append((last, last_version, cancel is not None)); progress('Updating knowledge base (missing ships)…')
                return dict(state='updated', version='v9', report='Knowledge update (missing ships):\n' + report(5, 0, 5))
            with patch.object(auto, 'run', fake_run):
                self.assertTrue(w.auto_knowledge()); self.assertFalse(w.auto_knowledge())   # one at a time
                self.assertFalse(w.idle_for_maintenance())
                self.assertTrue(w.knowledge_worker.wait(5000))
                for _ in range(20): app.processEvents()
            self.assertEqual(calls, [(0, '', True)]); self.assertIsNone(w.knowledge_worker)
            self.assertEqual(w.knowledge_sync_settings.value('launch_version'), 'v9')
            self.assertGreater(w.sync_number('launch_last'), 0)
            self.assertIn('updated to Wiki game version v9', w.output.toPlainText())
            self.assertIn('runs in the background', w.output.toPlainText())
            w.knowledge_launch.setChecked(False)
            self.assertEqual(w.knowledge_sync_settings.value('launch_update'), 'no')
            with patch.object(auto, 'run', side_effect=AssertionError('no update')):
                self.assertFalse(w.auto_knowledge())
            w.close()


if __name__ == '__main__':
    unittest.main()
