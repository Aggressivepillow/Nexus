import importlib.util
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.core import Knowledge
from sc_copilot.bootstrap_knowledge import TARGETS
from sc_copilot.knowledge_progress import measure, describe, WEEK
from sc_copilot import knowledge_autoupdate as auto, game_reader


def add(kb, category, count=1):
    with kb.connect() as db:
        db.executemany("INSERT INTO records(category,name,body,source,version) VALUES (?,?,?,'test','v1')",
                       [(category, f'{category} {i}', '{"inner_ports": true}') for i in range(count)])


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.kb = Knowledge(Path(self.folder.name) / 'kb.sqlite')

    def tearDown(self):
        self.folder.cleanup()

    def test_empty_then_partly_then_all(self):
        self.assertEqual(measure(self.kb)['percent'], 0)
        add(self.kb, 'ships'); add(self.kb, 'npcs')
        part = measure(self.kb)
        self.assertEqual((part['done'], part['total']), (2, len(TARGETS)))
        self.assertIn('locations', part['missing'])
        for target in TARGETS:
            if not target.startswith('group:'):
                add(self.kb, {'lifeforms': 'creatures', 'lore': 'galactapedia_details'}.get(target, target))
        self.assertLess(measure(self.kb)['percent'], 100)   # item groups are known only from the download note
        whole = measure(self.kb, succeeded={t for t in TARGETS if t.startswith('group:')})
        self.assertEqual((whole['percent'], whole['missing']), (100, ()))

    def test_article_texts_are_counted_apart(self):
        add(self.kb, 'comm_links_index', 4); add(self.kb, 'comm_links_details')
        state = measure(self.kb)
        self.assertEqual(state['articles'], (('Comm-Link articles', 1, 4),))
        text = describe(state, checked=1000, now=1000 + 60)
        self.assertIn('Comm-Link articles 25% (1 of 4)', text); self.assertIn('Next automatic check from', text)
        self.assertIn('is due', describe(state, checked=1000, now=1000 + WEEK))
        self.assertIn('are off', describe(state, automatic=False))


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.kb = Knowledge(Path(self.folder.name) / 'kb.sqlite')
        for category in auto.CORE + auto.LATER:
            add(self.kb, category)

    def tearDown(self):
        self.folder.cleanup()

    def run_check(self, **seen):
        calls = []
        def acquire(kb, *, discover, progress, cancel, targets):
            calls.append(targets)
            return ''.join(f'{t}: ok\n' for t in targets) + f'Completed {len(targets)}/{len(targets)} targets; 0 failed'
        args = dict(last_version='v1', archive_last=10 * WEEK, now=10 * WEEK + 100, discover=lambda: 'v2', acquire=acquire)
        args.update(seen)
        return auto.run(self.kb, **args), calls

    def test_within_a_week_nothing_is_contacted(self):
        def offline():
            raise AssertionError('no network')
        result, calls = self.run_check(checked=10 * WEEK, discover=offline)
        self.assertEqual((result['state'], calls), ('recent', []))
        self.assertEqual(auto.records(result, 1), {})
        self.assertIn('less than 7 days ago', auto.summary(result))

    def test_after_a_week_and_on_the_button_it_checks(self):
        for seen in (dict(checked=9 * WEEK), {}):
            result, calls = self.run_check(**seen)
            self.assertEqual(calls, [auto.GAME])
            self.assertEqual(auto.records(result, 7)['knowledge_checked'], 7)
        result, calls = self.run_check(discover=lambda: 'v1')
        self.assertEqual((result['state'], calls, auto.records(result, 7)), ('current', [], {'knowledge_checked': 7}))

    def test_failed_sets_are_finished_without_moving_the_week(self):
        result, calls = self.run_check(checked=10 * WEEK, failed=('ships',))
        self.assertEqual(calls, [('ships',)])
        saved = auto.records(result, 7)
        self.assertNotIn('knowledge_checked', saved); self.assertNotIn('launch_version', saved)


class NoReaderTests(unittest.TestCase):
    def test_wiki_part_still_runs(self):
        with tempfile.TemporaryDirectory() as data:
            text = game_reader.refresh(None, data, '', lambda kb, progress: 'Wiki done.', live=None)
        self.assertIn('Wiki done.', text); self.assertIn('not read', text)


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class TrackerWindowTests(unittest.TestCase):
    def test_tracker_fills_when_the_knowledge_tab_opens(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder, patch.object(desktop, 'DATA', Path(folder)):
            window = desktop.Window()
            add(window.kb, 'ships')
            window.tabs.setCurrentWidget(window.knowledge_page)
            self.assertIn(f'1 of {len(TARGETS)} sets', window.knowledge_tracker_note.text())
            self.assertEqual(window.knowledge_tracker.value(), 100 // len(TARGETS))
            window.close(); app.processEvents()


    def test_long_knowledge_buttons_leave_voice_listening_on(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication, QFileDialog
        from sc_copilot import desktop, stats_file
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder, patch.object(desktop, 'DATA', Path(folder)):
            window = desktop.Window()
            for button, target, extra in (
                    (window.read_game_stats, 'refresh', patch.object(game_reader, 'saved', lambda data: 'Nexus-RDR.exe')),
                    (window.load_stats_file, 'load', patch.object(QFileDialog, 'getOpenFileName', lambda *a: ('stats.json', '')))):
                release = threading.Event()
                module = game_reader if target == 'refresh' else stats_file
                window.wake_armed = True
                with extra, patch.object(module, target, lambda *a, **k: release.wait(5) and 'finished'), \
                        patch.object(window, 'stop_wake', side_effect=AssertionError('listening was stopped')):
                    button()
                    self.assertIsNone(window.worker)   # the main worker stays free for questions
                    self.assertIsNotNone(window.knowledge_worker)
                    self.assertTrue(window.wake_armed)
                    release.set()
                    self.assertTrue(window.knowledge_worker.wait(5000))
                    for _ in range(20):
                        app.processEvents()
                self.assertIsNone(window.knowledge_worker)
                self.assertIn('finished', window.diagnostics.toPlainText())
            window.wake_armed = False
            window.close(); app.processEvents()


if __name__ == '__main__':
    unittest.main()
