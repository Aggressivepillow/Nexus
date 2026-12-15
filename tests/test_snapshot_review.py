import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.snapshot_review import preview,replace
from sc_copilot.desktop_tools import inspect_backup

class SnapshotReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.kb=Knowledge(self.root/'data.sqlite')
        self.path=self.root/'snapshot.json'
        self.write({'ships':[{'name':'New ship','version':'v1'}]})
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Old ship','{}','fixture','old'))
    def write(self,obj):
        self.path.write_text(json.dumps(obj),encoding='utf-8')
        self.digest=hashlib.sha256(self.path.read_bytes()).hexdigest()
    def names(self):
        with self.kb.connect() as db:return [r[0] for r in db.execute('SELECT name FROM records')]
    def test_preview_no_change(self):
        self.assertIn('1 incoming records',preview(self.kb,self.path,self.digest))
        self.assertEqual(self.names(),['Old ship'])
        self.assertEqual(list(self.root.glob('pre-import-*')),[])
    def test_import_creates_verified_recovery(self):
        result=replace(self.kb,self.path,self.digest)
        self.assertIn('Verified snapshot imported: 1',result)
        self.assertEqual(self.names(),['New ship'])
        recovery,=self.root.glob('pre-import-*.sqlite')
        digest=hashlib.sha256(recovery.read_bytes()).hexdigest()
        self.assertIn(digest,result)
        self.assertIn('1 knowledge records',inspect_backup(self.kb,recovery,digest))
    def test_invalid_snapshot_no_backup_or_change(self):
        with self.assertRaises(ValueError):replace(self.kb,self.path,'0'*64)
        self.write({'ships':[None]})
        with self.assertRaises(ValueError):replace(self.kb,self.path,self.digest)
        self.assertEqual(self.names(),['Old ship'])
        self.assertEqual(list(self.root.glob('pre-import-*')),[])
    def test_backup_failure_prevents_import(self):
        with patch('sc_copilot.desktop_tools.backup',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):replace(self.kb,self.path,self.digest)
        self.assertEqual(self.names(),['Old ship'])
    def test_failed_import_retains_backup(self):
        with patch.object(self.kb,'ingest',side_effect=ValueError('fixture')):
            result=replace(self.kb,self.path,self.digest)
        self.assertIn('Import failed',result)
        self.assertIn('SHA-256',result)
        self.assertEqual(len(list(self.root.glob('pre-import-*.sqlite'))),1)
        self.assertEqual(self.names(),['Old ship'])
