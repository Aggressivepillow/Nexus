"""Blueprints in the launch knowledge download, and the total % complete shown in Diagnostics (owner requests 2026-12-20)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.core import Knowledge
from sc_copilot import knowledge_autoupdate as auto
from sc_copilot.bootstrap_knowledge import TARGETS, ARCHIVES, BLUEPRINT_TARGETS, acquire, percent, update
from sc_copilot.blueprint_knowledge import normalize, report
from sc_copilot.gameplay import command

DAY = auto.DAY
NOW = 100 * DAY


class BlueprintTargetTests(unittest.TestCase):
    def test_blueprints_are_versioned_game_data(self):
        self.assertIn('blueprints_index', TARGETS)
        self.assertNotIn('blueprints_index', ARCHIVES)
        self.assertIn('blueprints_index', auto.GAME)

    def test_routes_to_versioned_index_update(self):
        with patch('sc_copilot.knowledge_sync.index_update', return_value='index') as index:
            self.assertEqual(update('kb', 'blueprints_index', 'v1'), 'index')
        index.assert_called_once_with('kb', 'blueprints_index', 'v1')

    def test_missing_blueprints_download_alone_when_game_data_is_current(self):
        fresh = dict(last=NOW - DAY, last_version='v1', archive_last=NOW - DAY)
        targets, reason = auto.plan([], 'v1', NOW, extra=BLUEPRINT_TARGETS, **fresh)
        self.assertEqual((targets, reason), (BLUEPRINT_TARGETS, 'blueprints missing'))
        self.assertEqual(auto.plan([], 'v1', NOW, **fresh), ((), ''))
        targets, _ = auto.plan([], 'v2', NOW, extra=BLUEPRINT_TARGETS, **fresh)     # a version change already includes them
        self.assertEqual(targets, auto.GAME)
        scope = auto.scope(BLUEPRINT_TARGETS)                                      # catch-up must not postpone game data
        self.assertEqual(scope, dict(game=False, archive=False, blueprints=True, items=False))
        self.assertEqual(auto.records(dict(state='updated', version='v1', **scope), 5), {})
        self.assertIn('blueprints refreshed', auto.summary(dict(state='updated', version='v1', **scope)))

    def test_missing_extra_reads_the_database(self):
        with tempfile.TemporaryDirectory() as folder:
            kb = Knowledge(Path(folder) / 'kb.sqlite')
            self.assertEqual(auto.missing_extra(kb), auto.LATER)
            with kb.connect() as db:
                db.execute("INSERT INTO records VALUES ('blueprints_index','X','{}','test','v1')")
            self.assertEqual(auto.missing_extra(kb), auto.UNGROUPED_ITEMS)
            with kb.connect() as db:
                db.executemany("INSERT INTO records VALUES (?,'X','{}','test','v1')", [(c,) for c in auto.UNGROUPED_ITEMS])
            self.assertEqual(auto.missing_extra(kb), ())
            with kb.connect() as db:
                db.execute("INSERT INTO records VALUES ('ships','Old','{}','test','v1')")   # stored without inner ports
            self.assertEqual(auto.missing_extra(kb), ('ships',))
            with kb.connect() as db:
                db.execute("INSERT INTO records VALUES ('ships','New','{\"inner_ports\": true}','test','v1')")
            self.assertEqual(auto.missing_extra(kb), ())


class UnnamedBlueprintTests(unittest.TestCase):
    def test_record_without_output_name_is_named_from_its_key(self):
        # Real Wiki shape (4.10.3): output.name null for BP_CRAFT_RADR_RSI_S04_Polaris; it used to fail all 1,634.
        row = normalize({'uuid': 'u1', 'key': 'BP_CRAFT_RADR_RSI_S04_Polaris', 'output_name': None,
                         'output': {'uuid': 'o1', 'name': None, 'class': 'radr_rsi_s04_polaris'}})
        self.assertEqual(row['name'], 'RADR RSI S04 Polaris')
        row = normalize({'uuid': 'u2', 'output': {'name': None, 'class': 'cool_s04_pioneer'}})
        self.assertEqual(row['name'], 'cool s04 pioneer')
        with self.assertRaises(ValueError):
            normalize({'uuid': 'u3', 'output': {'name': None}})


class BlueprintLookupTests(unittest.TestCase):
    def test_lookup_without_version_uses_newest_stored(self):
        with tempfile.TemporaryDirectory() as folder:
            kb = Knowledge(Path(folder) / 'kb.sqlite')
            row = dict(uuid='u1', name='Omnisky III Cannon', requested_version='v2', version='v2', craft_time_seconds=540,
                       is_available_by_default=False,
                       ingredients=[{'name': 'Agricium', 'kind': 'resource', 'quantity_scu': 0.36, 'quantity': None}])
            with kb.connect() as db:
                db.execute("INSERT INTO records VALUES ('blueprints_index',?,?,'test','v2')", (row['name'], json.dumps(row)))
            result = command(kb, '/blueprint Omnisky III Cannon')
            self.assertIn('requested patch v2', result)
            self.assertIn('Agricium | kind: resource | quantity_scu: 0.36', result)
            self.assertIn('Available by default: no', result)
            self.assertIn('No local blueprint named Nothing', report(kb, 'Nothing'))


class TotalPercentTests(unittest.TestCase):
    def test_percent_and_parse(self):
        self.assertEqual((percent(0, 4), percent(1, 3), percent(4, 4), percent(0, 0)), (0, 33, 100, 100))
        self.assertEqual(auto.total_percent('[2/4] ships: ok (total 50% complete)'), 50)
        self.assertIsNone(auto.total_percent('no number here'))

    def test_acquire_lines_carry_total(self):
        with tempfile.TemporaryDirectory() as folder:
            kb = Knowledge(Path(folder) / 'kb.sqlite')
            seen = []
            acquire(kb, discover=lambda: 'v1', updater=lambda *a: 'ok', progress=seen.append, targets=('ships', 'missions'),
                    workers=1)
            values = [auto.total_percent(line) for line in seen if auto.total_percent(line) is not None]
            self.assertEqual(values, [0, 50, 50, 100])
            seen.clear()
            # In parallel both start at 0%; the total still only rises and ends at 100%.
            acquire(kb, discover=lambda: 'v1', updater=lambda *a: 'ok', progress=seen.append, targets=('ships', 'missions'))
            values = [auto.total_percent(line) for line in seen if auto.total_percent(line) is not None]
            self.assertEqual(values, sorted(values))
            self.assertEqual((values[0], values[-1]), (0, 100))

    def test_launch_check_reports_start_and_end(self):
        with tempfile.TemporaryDirectory() as folder:
            kb = Knowledge(Path(folder) / 'kb.sqlite')
            with kb.connect() as db:
                db.executemany("INSERT INTO records VALUES (?,?,'{\"inner_ports\": true}','test','v1')",
                               [(c, c) for c in auto.CORE + auto.LATER])
            lines = []
            result = auto.run(kb, last=NOW, last_version='v1', archive_last=NOW, now=NOW, progress=lines.append,
                              discover=lambda: 'v1', acquire=lambda *a, **k: self.fail('nothing due'))
            self.assertEqual(result['state'], 'current')
            self.assertEqual([auto.total_percent(l) for l in lines], [0, 100])


if __name__ == '__main__':
    unittest.main()
