import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.archive_acquisition import propose
from sc_copilot.delta import apply_delta,manifest
from sc_copilot.knowledge_history import rollback_latest

class ArchiveAcquisitionTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.kb=Knowledge(self.root/'kb.sqlite')
        self.row={'id':'fixture-1','title':'Fixture lore','text':'Synthetic history','link':'https://example.com/lore','source':'Synthetic fixture'}

    def stage(self,rows,filename='proposal.json'):
        source=self.root/'source.json';dest=self.root/filename
        source.write_text(json.dumps({'galactapedia_local':rows}),encoding='utf-8')
        return propose(self.kb,source,hashlib.sha256(source.read_bytes()).hexdigest(),dest),dest

    def test_additive_apply_and_rollback(self):
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('galactapedia_details','Provider fixture','{"title":"Provider fixture","id":"fixture-1"}','fixture','Unknown'))
        before=manifest(self.kb)
        report,p=self.stage([self.row])
        self.assertIn('1 added',report);self.assertEqual(manifest(self.kb),before)
        apply_delta(self.kb,p,hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(manifest(self.kb)['galactapedia_details'],before['galactapedia_details'])
        self.assertIn('galactapedia_local',manifest(self.kb))
        report,p2=self.stage([self.row],'repeat.json')
        self.assertIn('No changes',report);self.assertFalse(p2.exists())
        rollback_latest(self.kb);self.assertEqual(manifest(self.kb),before)

    def test_conflicting_existing_identity_rejected(self):
        _,p=self.stage([self.row])
        apply_delta(self.kb,p,hashlib.sha256(p.read_bytes()).hexdigest())
        before=manifest(self.kb)
        with self.assertRaisesRegex(ValueError,'Conflicting archive identity'):
            self.stage([{**self.row,'text':'Other content'}],'conflict.json')
        self.assertEqual(manifest(self.kb),before)
        self.assertFalse((self.root/'conflict.json').exists())

    def test_invalid_metadata_and_duplicate_source_rejected(self):
        for rows in ([self.row,self.row],[{**self.row,'link':'https://user:pass@example.com'}],
                     [{**self.row,'link':'https://example.com/?token=secret'}],[{**self.row,'version':'v1'}]):
            with self.assertRaises(ValueError):self.stage(rows)
            self.assertFalse((self.root/'proposal.json').exists())

    def test_hash_mismatch_and_protected_paths(self):
        src=self.root/'source.json';src.write_text('{}')
        with self.assertRaises(ValueError):propose(self.kb,src,'0'*64,self.root/'proposal.json')
        with self.assertRaises(ValueError):propose(self.kb,src,'0'*64,self.kb.path)
        self.assertFalse((self.root/'proposal.json').exists())
