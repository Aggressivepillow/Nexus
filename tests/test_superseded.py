import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from sc_copilot import ready_records
from sc_copilot.core import Knowledge
from sc_copilot.delta import apply_delta
from sc_copilot.editor import names
from sc_copilot.gameplay import named, records
from sc_copilot.knowledge_history import rollback_latest
from sc_copilot.reconciliation import export
from sc_copilot.ship_catalog import ships
from sc_copilot.superseded import CURRENT

OLD, FILE, NEW = '4.10.3-LIVE.100', '5.0.0-LIVE.200', '5.0.0-LIVE.300'


def row(uid, name, version, **more):
    return {'uuid': uid, 'name': name, 'version': version, 'class_name': 'ORIG_' + name, **more}


class SupersededTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name);self.path = self.root / 'db.sqlite';self.kb = Knowledge(self.path)

    def save(self, rows, category='ships'):
        with self.kb.connect() as db:
            for r in rows:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (category, r['name'], json.dumps(r), 'fixture', r['version']))
        self.kb = Knowledge(self.path)      # as at the next start

    def count(self, where=''):
        with self.kb.connect() as db:
            return db.execute('SELECT count(*) FROM records' + where).fetchone()[0]

    def test_three_copies_give_one_answer_and_all_stay_saved(self):
        self.save([row('a', 'X1', OLD), row('a', 'X1', FILE, stats_file=True), row('a', 'X1', NEW)])
        self.assertEqual(named(self.kb, 'ships', 'X1')['version'], NEW)
        self.assertEqual([r['version'] for r in records(self.kb, 'ships')], [NEW])
        self.assertEqual([r['version'] for r in ships(self.kb)], [NEW])
        self.assertEqual(names(self.kb)[0], ['X1'])
        with self.kb.connect() as db:
            self.assertEqual([r['version'] for r in ready_records.rows(db, 'ships')], [NEW])
        self.assertEqual([hit[4] for hit in self.kb.search('X1')], [NEW])
        self.assertEqual([hit[4] for hit in self.kb.search('X1', version=OLD)], [OLD])
        self.assertEqual(self.count(), 3)

    def test_the_wiki_wins_over_a_stats_file_within_a_patch_and_a_newer_patch_wins_over_both(self):
        self.save([row('a', 'X1', NEW), row('a', 'X1', '5.0.0-LIVE.400', stats_file=True)])
        self.assertEqual(named(self.kb, 'ships', 'X1')['version'], NEW)
        self.save([row('a', 'X1', '5.1.0-LIVE.1', stats_file=True)])
        self.assertEqual(named(self.kb, 'ships', 'X1')['version'], '5.1.0-LIVE.1')

    def test_same_build_prefers_wiki_in_either_order_without_deleting_rows(self):
        self.save([row('a','X1',NEW,stats_file=True),row('a','X1',NEW),
                   row('b','X2',NEW),row('b','X2',NEW,stats_file=True)])
        for name in ('X1','X2'):
            self.assertNotIn('stats_file',named(self.kb,'ships',name))
        self.assertEqual(self.count(),4)

    def test_equal_rank_is_not_resolved_by_import_order(self):
        self.save([row('a','First',NEW),row('a','Second',NEW)],'items_Shield')
        self.assertEqual(self.count(' WHERE '+CURRENT),2)

    def test_blueprint_defaults_to_highest_patch_then_build_in_both_orders(self):
        from sc_copilot.blueprint_knowledge import report
        for name, versions in [('A',[NEW,FILE,OLD]),('B',[OLD,FILE,NEW])]:
            self.save([row(name,name,v,requested_version=v) for v in versions],'blueprints_index')
            self.assertIn('requested patch '+NEW,report(self.kb,name))
            self.assertIn('1 matching local blueprint',report(self.kb,OLD,name))

    def test_only_copy_and_records_without_an_id_are_kept(self):
        self.save([row('a', 'Gone', OLD), row('b', 'X1', NEW), {'name': 'Lore', 'version': OLD}, {'name': 'Lore', 'version': NEW}])
        self.assertEqual(self.count(' WHERE ' + CURRENT), 4)
        self.assertEqual(named(self.kb, 'ships', 'Gone')['version'], OLD)

    def test_a_dropped_variant_of_the_same_name_does_not_make_the_ship_ambiguous(self):
        self.save([row('a', 'X1', OLD), row('a', 'X1', NEW), row('b', 'X1', OLD, class_name='ORIG_X1_Show')])
        self.assertEqual(named(self.kb, 'ships', 'X1')['uuid'], 'a')

    def test_an_update_and_its_rollback_keep_the_list_right(self):
        self.save([row('a', 'X1', OLD)])
        proposal = self.root / 'delta.json'
        export(self.kb, ['ships'], '5.0.0-LIVE.300', proposal, fetcher=lambda category, version: [row('a', 'X1', version)])
        apply_delta(self.kb, proposal, hashlib.sha256(proposal.read_bytes()).hexdigest())
        self.assertEqual((self.count(), self.count(' WHERE ' + CURRENT)), (2, 1))
        self.assertEqual(named(self.kb, 'ships', 'X1')['version'], NEW)
        rollback_latest(self.kb)
        self.assertEqual((self.count(), self.count(' WHERE ' + CURRENT)), (1, 1))
        self.assertEqual(named(self.kb, 'ships', 'X1')['version'], OLD)


if __name__ == '__main__':
    unittest.main()
