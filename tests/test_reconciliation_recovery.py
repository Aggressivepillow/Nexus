import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing

from sc_copilot.core import Knowledge
from sc_copilot.reconciliation import reconcile,export,gaps
from sc_copilot.delta import apply_delta
from sc_copilot.desktop_tools import backup,inspect_backup,recovery_copy,restore
from sc_copilot.release import sha256_file


class ReconciliationRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.kb=Knowledge(self.root/'knowledge.sqlite')

    def ingest(self,rows):
        p=self.root/'snapshot.json'
        p.write_text(json.dumps({'ships':rows}),encoding='utf-8')
        self.kb.ingest(p)

    def test_reconcile_retains_other_versions_and_absent_entities(self):
        old=[{'uuid':'a','name':'A','version':'v1'},
             {'uuid':'a','name':'A','version':'v2','local':'preserve'},
             {'uuid':'b','name':'B','version':'v2'},
             {'name':'Unknown'}]
        new=[{'uuid':'a','name':'A updated','version':'v2'},
             {'uuid':'c','name':'C','version':'v2'}]
        rows,counts=reconcile(old,new,'ships','v2')
        self.assertEqual(counts['changed'],1)
        self.assertEqual(counts['added'],1)
        self.assertEqual(counts['retained'],3)
        self.assertEqual(counts['not_returned'],1)
        self.assertEqual(len(rows),5)
        self.assertEqual(rows[1]['local'],'preserve')
        self.assertIn(old[0],rows)
        self.assertIn(old[2],rows)
        self.assertIn(old[3],rows)

    def test_conflicting_identity_rejected(self):
        a={'uuid':'a','name':'A','version':'v2'}
        b={**a,'name':'conflict'}
        with self.assertRaises(ValueError):reconcile([a,b],[a],'ships','v2')
        with self.assertRaises(ValueError):reconcile([a],[a,a],'ships','v2')
        with self.assertRaises(ValueError):reconcile([a],[a],'ships','v1')
        with self.assertRaises(ValueError):reconcile([a],[],'ships','v2')
        rows,counts=reconcile([a,a],[a],'ships','v2')
        self.assertEqual(rows,[a])
        self.assertEqual(counts['exact_duplicates'],1)

    def test_export_review_and_baseline_guard(self):
        a={'uuid':'a','name':'A','version':'v1'}
        b={'uuid':'b','name':'B','version':'v2'}
        self.ingest([a])
        proposal=self.root/'update.json'
        result=export(self.kb,['ships'],'v2',proposal,fetcher=lambda *_:[b])
        self.assertIn('no knowledge changed',result)
        self.assertEqual(self.kb.search('B'),[])
        digest=sha256_file(proposal)
        apply_delta(self.kb,proposal,digest)
        self.assertEqual(len(self.kb.search('B')),1)
        self.assertEqual(len(self.kb.search('Aaa')),0)
        with self.kb.connect() as db:
            self.assertEqual(db.execute("SELECT version FROM records ORDER BY version").fetchall(),[('v1',),('v2',)])
        with self.assertRaises(ValueError):apply_delta(self.kb,proposal,digest)
        noop=self.root/'noop.json'
        self.assertIn('no file written',export(self.kb,['ships'],'v2',noop,fetcher=lambda *_:[b]))
        self.assertFalse(noop.exists())

    def test_gap_report(self):
        self.ingest([{'name':'No identity','version':'v2'},
                     {'uuid':'a','name':'A','version':'v2'},
                     {'uuid':'a','name':'A duplicate','version':'v2'}])
        report=gaps(self.kb,'v2')
        self.assertIn('ships: 3/3 exact rows; 1 missing UUID; 1 repeated UUID groups',report)
        self.assertIn('locations: 0/0 exact rows',report)
        self.assertIn('missions: 0/0 exact rows',report)

    def test_verified_backup_preview_and_separate_recovery(self):
        self.ingest([{'uuid':'a','name':'Ship','version':'v1'}])
        self.kb.remember('private question','private answer')
        saved=self.root/'backup.sqlite'
        backup(self.kb,saved)
        digest=sha256_file(saved)
        self.assertIn('FTS5 integrity-check passed',inspect_backup(self.kb,saved,digest))
        self.kb.remember('later question','later answer')
        output=self.root/'recovery.sqlite'
        self.assertIn('Live database unchanged',recovery_copy(self.kb,saved,digest,output))
        with closing(sqlite3.connect(output)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM history').fetchone()[0],1)
        self.assertEqual(len(self.kb.history()),2)
        with self.assertRaises(ValueError):recovery_copy(self.kb,saved,digest,output)
        with self.assertRaises(ValueError):recovery_copy(self.kb,saved,digest,self.kb.path)

    def test_invalid_backup_does_not_replace_live_data(self):
        self.kb.remember('live','answer')
        bad=self.root/'bad.sqlite'
        with closing(sqlite3.connect(bad)) as db:
            with db:db.execute('CREATE TABLE wrong(x)')
        digest=sha256_file(bad)
        with self.assertRaises(ValueError):inspect_backup(self.kb,bad,digest)
        with self.assertRaises(ValueError):restore(self.kb,bad,digest)
        output=self.root/'bad-recovery.sqlite'
        with self.assertRaises(ValueError):recovery_copy(self.kb,bad,digest,output)
        self.assertFalse(output.exists())
        self.assertEqual(self.kb.history(),[('live','answer')])

    def test_restore_reports_pre_restore_checksum(self):
        self.kb.remember('saved','answer')
        saved=self.root/'saved.sqlite'
        backup(self.kb,saved)
        self.kb.remember('later','answer')
        report=restore(self.kb,saved,sha256_file(saved))
        previous=list(self.root.glob('pre-restore-*.sqlite'))
        self.assertEqual(len(previous),1)
        self.assertIn(sha256_file(previous[0]),report)
        self.assertEqual(self.kb.history(),[('saved','answer')])


if __name__=='__main__':unittest.main()
