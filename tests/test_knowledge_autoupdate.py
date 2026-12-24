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

DAY = auto.DAY
WEEK = 7 * DAY
MONTH = 30 * DAY
NOW = 100 * DAY


def seed(kb, categories=auto.CORE + auto.LATER):
    with kb.connect() as db:
        db.executemany("INSERT INTO records(category,name,body,source,version) VALUES (?,?,?,'test','v1')",
                       [(cat, f'{cat} {i}', '{"inner_ports": true}') for i, cat in enumerate(categories)])


def report(successes, failures, total=len(TARGETS)):
    return f'Knowledge acquisition: v\nCompleted {successes}/{total} targets; {failures} failed or deferred; 0 not attempted.'


class PlanTests(unittest.TestCase):
    def test_only_what_can_have_changed(self):
        fresh = dict(last_version='v1', archive_last=NOW - DAY)
        self.assertEqual(auto.plan(['ships'], 'v1', NOW, **fresh), (TARGETS, 'missing ships'))
        self.assertEqual(auto.plan([], 'v1', NOW, **fresh), ((), ''))                      # nothing to fetch
        targets, reason = auto.plan([], 'v2', NOW, **fresh)                                 # new game version
        self.assertEqual(targets, auto.GAME); self.assertIn('Wiki game version v2, was v1', reason)
        self.assertNotIn('lore', targets)
        self.assertEqual(auto.plan([], 'v1', NOW + 100 * WEEK, last_version='v1', archive_last=NOW + 100 * WEEK), ((), ''))   # age alone downloads nothing
        targets, reason = auto.plan([], 'v1', NOW, failed=('ships', 'lore', ''), **fresh)
        self.assertEqual(targets, ('ships',)); self.assertIn('failed last time', reason)
        self.assertEqual(auto.plan([], 'v1', NOW, last_version='v1', archive_last=NOW - WEEK), ((), ''))   # lore is monthly
        targets, reason = auto.plan([], 'v1', NOW, last_version='v1', archive_last=NOW - MONTH)
        self.assertEqual(targets, auto.ARCHIVE); self.assertIn('lore', reason)
        targets, _ = auto.plan([], 'v1', NOW)                                               # never recorded
        self.assertEqual(set(targets), set(TARGETS))
        targets, _ = auto.plan([], 'v1', NOW, last_version='v1', archive_last=NOW + DAY)  # clock moved back
        self.assertEqual(targets, auto.ARCHIVE)
        self.assertEqual(set(auto.GAME) | set(auto.ARCHIVE), set(TARGETS))
        self.assertFalse(set(auto.GAME) & set(auto.ARCHIVE))

    def test_completed_parse(self):
        self.assertEqual(auto.completed(report(3, 2, 5)), (3, 5, 2))
        self.assertIsNone(auto.completed('nothing'))

    def test_records_only_parts_that_ran(self):
        self.assertEqual(auto.records(dict(state='updated', version='v2', game=True, archive=False), 5),
                         dict(launch_last=5, launch_version='v2'))
        self.assertEqual(auto.records(dict(state='partial', version='v2', game=False, archive=True), 5),
                         dict(launch_archive_last=5))
        for state in ('current', 'failed', 'stopped', 'deferred'):
            self.assertEqual(auto.records(dict(state=state, version='v2', game=True, archive=True), 5), {})


class RunTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.kb = Knowledge(Path(self.folder.name) / 'kb.sqlite')

    def tearDown(self):
        self.folder.cleanup()

    def test_empty_database_downloads_everything(self):
        calls, lines = [], []
        def acquire(kb, *, discover, progress, cancel, targets):
            calls.append((discover(), targets)); progress('[1/1] ships: ok'); return report(len(targets), 0)
        result = auto.run(self.kb, last_version='v1', archive_last=NOW, now=NOW, progress=lines.append,
                          discover=lambda: 'v1', acquire=acquire)
        self.assertEqual(calls, [('v1', TARGETS)])
        self.assertEqual((result['state'], result['game'], result['archive']), ('updated', True, True))
        self.assertIn('missing ships, locations, missions', lines[1])   # lines[0]: version check, total 0%
        self.assertIn('game data and lore refreshed for Wiki game version v1', auto.summary(result))

    def test_current_knowledge_is_not_downloaded_again(self):
        seed(self.kb)
        result = auto.run(self.kb, last_version='v1', archive_last=NOW - DAY, now=NOW,
                          discover=lambda: 'v1', acquire=lambda *a, **k: self.fail('no download'))
        self.assertEqual(result['state'], 'current')
        self.assertEqual(auto.records(result, NOW), {'knowledge_checked': NOW})   # only the check time, for the 7-day spacing
        self.assertIn('up to date', auto.summary(result))

    def test_item_types_added_later_are_fetched_once_without_postponing_the_full_check(self):
        seed(self.kb, auto.CORE + ('blueprints_index',))   # an install from before these item types were downloaded
        self.assertEqual(auto.missing_extra(self.kb), auto.UNGROUPED_ITEMS)
        seen = []
        def acquire(kb, **k):
            seen.append(k['targets']); return report(len(k['targets']), 0, len(k['targets']))
        result = auto.run(self.kb, last_version='v1', archive_last=NOW - DAY, now=NOW,
                          discover=lambda: 'v1', acquire=acquire)
        self.assertEqual(seen, [auto.UNGROUPED_ITEMS])
        self.assertEqual((result['state'], result['game'], result['items'], result['blueprints']), ('updated', False, True, False))
        self.assertIn('some item types missing', result['report']); self.assertIn('missing ship and item details refreshed', auto.summary(result))
        self.assertNotIn('launch_version', auto.records(result, NOW))
        self.assertIn('blueprints and some item types missing', auto.plan([], 'v1', NOW, last_version='v1', archive_last=NOW - DAY, extra=auto.LATER)[1])

    def test_new_game_version_fetches_game_data_only(self):
        seed(self.kb)
        seen, lines = [], []
        def acquire(kb, **k):
            seen.append((k['discover'](), k['targets'])); return report(len(k['targets']) - 2, 2, len(k['targets']))
        result = auto.run(self.kb, last_version='v1', archive_last=NOW - DAY, now=NOW,
                          progress=lines.append, discover=lambda: 'v2', acquire=acquire)
        self.assertEqual(seen, [('v2', auto.GAME)])
        self.assertEqual((result['state'], result['game'], result['archive']), ('partial', True, False))
        self.assertIn(f'{len(auto.GAME)} of {len(TARGETS)} categories', lines[1])
        self.assertIn('game data refreshed', auto.summary(result)); self.assertIn('2 of', auto.summary(result))

    def test_what_the_sync_already_saved_for_this_version_is_skipped(self):
        seed(self.kb)
        seen = []
        def acquire(kb, **k):
            seen.append(k['targets']); return report(len(k['targets']), 0, len(k['targets']))
        auto.run(self.kb, last_version='v1', archive_last=NOW, now=NOW, discover=lambda: 'v2', acquire=acquire,
                 have={'ships': 'v2', 'locations': 'v1'})
        self.assertEqual(seen, [tuple(t for t in auto.GAME if t != 'ships')])
        result = auto.run(self.kb, last_version='v1', archive_last=NOW, now=NOW, discover=lambda: 'v2',
                          acquire=lambda *a, **k: self.fail('no download'), have={t: 'v2' for t in auto.GAME})
        self.assertEqual(result['state'], 'current')

    def test_offline_keeps_knowledge_and_retries_next_launch(self):
        seed(self.kb)
        def offline(): raise OSError('fixture')
        result = auto.run(self.kb, discover=offline, acquire=lambda *a, **k: self.fail('no download'))
        self.assertEqual(result['state'], 'failed')
        self.assertEqual(auto.records(result, NOW), {})
        self.assertIn('could not reach the Star Citizen Wiki (OSError)', auto.summary(result))
        nothing = auto.run(self.kb, discover=lambda: 'v1', acquire=lambda kb, **k: report(0, 5))
        self.assertEqual(nothing['state'], 'failed')
        self.assertEqual(auto.records(nothing, NOW), {})

    def test_real_acquire_runs_only_selected_targets_and_cancel_stops(self):
        seed(self.kb)
        done = []
        def updater(kb, target, version):
            done.append(target); return 'ok'
        acquire = lambda kb, **k: real_acquire(kb, updater=updater, **k)
        result = auto.run(self.kb, last_version='v1', archive_last=NOW - MONTH, now=NOW,
                          discover=lambda: 'v1', acquire=acquire)
        self.assertEqual(sorted(done), sorted(auto.ARCHIVE)); self.assertEqual(result['state'], 'updated')   # parallel: any order
        self.assertIn(f'Completed {len(auto.ARCHIVE)}/{len(auto.ARCHIVE)} targets', result['report'])
        cancel = threading.Event(); done.clear()
        def stopping(kb, target, version):
            done.append(target); cancel.set(); return 'ok'
        result = auto.run(self.kb, cancel=cancel, now=NOW, discover=lambda: 'v1',
                          acquire=lambda kb, **k: real_acquire(kb, updater=stopping, workers=1, **k))
        self.assertEqual(done, [TARGETS[0]])
        self.assertEqual(result['state'], 'stopped')
        self.assertIn('Stopped before', result['report'])
        self.assertIn('next launch', auto.summary(result))
        with self.assertRaises(ValueError):
            real_acquire(self.kb, discover=lambda: 'v1', updater=updater, targets=())

    def test_finished_categories_are_remembered_and_failed_ones_noted(self):
        text = 'Completed 1/3 targets; 2 failed or deferred; 0 not attempted.\nships: 1 rows committed.\nlocations: failed (ValueError); previous records retained.'
        result = auto.run(self.kb, now=NOW, discover=lambda: 'v1', acquire=lambda kb, **k: text)
        saved = auto.records(result, NOW)
        self.assertEqual(saved['success_scope/ships'], 'v1'); self.assertNotIn('success_scope/locations', saved)
        self.assertIn('locations', saved['launch_failed'].split(',')); self.assertNotIn('ships', saved['launch_failed'].split(','))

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
            def fake_run(kb, *, failed, have, last_version, archive_last, cancel, progress, checked):
                calls.append((failed, last_version, archive_last, cancel is not None)); progress('Updating knowledge base (missing ships)…'); progress('[2/5] ships: ok (total 40% complete)')
                return dict(state='updated', version='v9', game=True, archive=True,
                            report='Knowledge update (missing ships):\n' + report(5, 0, 5))
            with patch.object(auto, 'run', fake_run):
                self.assertTrue(w.auto_knowledge()); self.assertFalse(w.auto_knowledge())   # one at a time
                self.assertFalse(w.idle_for_maintenance())
                self.assertTrue(w.knowledge_worker.wait(5000))
                for _ in range(20): app.processEvents()
            self.assertEqual(calls, [(('',), '', 0, True)]); self.assertIsNone(w.knowledge_worker)
            self.assertEqual(w.knowledge_sync_settings.value('launch_version'), 'v9')
            self.assertGreater(w.sync_number('launch_last'), 0); self.assertGreater(w.sync_number('launch_archive_last'), 0)
            self.assertIn('refreshed for Wiki game version v9', w.output.toPlainText())
            self.assertIn('runs in the background', w.output.toPlainText())
            self.assertEqual(w.knowledge_progress.value(), 40)                   # total % bar in Diagnostics
            self.assertTrue(w.knowledge_progress.isHidden())                     # hidden again when the run ends
            w.show_knowledge_progress(55, 'Automatic knowledge sync, checking ships')
            self.assertFalse(w.knowledge_progress.isHidden()); self.assertIn('total %p% complete', w.knowledge_progress.format())
            w.hide_knowledge_progress()
            w.knowledge_sync_settings.setValue('success_scope/ships', 'v9')
            w.knowledge_replaced('Operation failed: ValueError'); self.assertEqual(w.knowledge_sync_settings.value('launch_version'), 'v9')
            w.knowledge_replaced('Imported'); self.assertFalse(w.knowledge_sync_settings.value('launch_version'))
            self.assertFalse(w.knowledge_sync_settings.value('success_scope/ships'))
            w.knowledge_launch.setChecked(False)
            self.assertEqual(w.knowledge_sync_settings.value('launch_update'), 'no')
            with patch.object(auto, 'run', side_effect=AssertionError('no update')):
                self.assertFalse(w.auto_knowledge())
            w.close()


if __name__ == '__main__':
    unittest.main()
