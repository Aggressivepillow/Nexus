import hashlib
import json
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.import_boundary import SNAPSHOT
from sc_copilot.delta import apply_delta,fingerprint
from sc_copilot.desktop_tools import backup,restore
from sc_copilot.release import sha256_file

class ImportBoundaryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.kb=Knowledge(self.root/'db.sqlite')
        self.path=self.root/'snapshot.json'
        self.path.write_text('{"ships":[{"name":"Gladius"}]}')
        self.kb.ingest(self.path)

    def unchanged(self):
        self.assertEqual(self.kb.search('Gladius')[0][1],'Gladius')

    def test_deep_json_and_bad_metadata_rollback(self):
        for raw in ('{"ships":[{"name":"Arrow","nested":'+'['*70+'0'+']'*70+'}]}',
                    '{"invalid category":[{"name":"Arrow"}]}',
                    '{"ships":[{"name":"Arrow"},{"name":{"invalid":"nested"}}]}',
                    '{"ships":[{"name":"Arrow","version":"bad\\nversion"}]}'):
            self.path.write_text(raw)
            with self.assertRaises(ValueError):self.kb.ingest(self.path)
            self.unchanged()

    def test_zip_member_type_and_count(self):
        z=self.root/'snapshot.zip'
        with zipfile.ZipFile(z,'w') as archive:
            info=zipfile.ZipInfo(SNAPSHOT)
            info.create_system=3
            info.external_attr=(stat.S_IFLNK|0o777)<<16
            archive.writestr(info,'{"ships":[{"name":"Arrow"}]}')
        with self.assertRaises(ValueError):self.kb.ingest(z)
        with zipfile.ZipFile(z,'w') as archive:
            archive.writestr(SNAPSHOT,'{"ships":[{"name":"Arrow"}]}')
            archive.writestr('extra.txt','extra')
        with patch('sc_copilot.import_boundary.MAX_MEMBERS',1):
            with self.assertRaises(ValueError):self.kb.ingest(z)
        self.unchanged()

    def test_zip_compressed_and_plain_size_bounds(self):
        z=self.root/'snapshot.zip'
        with zipfile.ZipFile(z,'w',compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(SNAPSHOT,json.dumps({'ships':[{'name':'Arrow','detail':'x'*4096}]}))
        with patch('sc_copilot.import_boundary.MAX_BYTES',1024):
            with self.assertRaises(ValueError):self.kb.ingest(z)
        self.unchanged()

    def test_delta_rejects_invalid_metadata(self):
        with self.kb.connect() as db:base=fingerprint(db,'ships')
        raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':{'ships':{'base_sha256':base,'records':[{'name':['Arrow']}]}}}).encode()
        self.path.write_bytes(raw)
        with self.assertRaises(ValueError):apply_delta(self.kb,self.path,hashlib.sha256(raw).hexdigest())
        self.unchanged()

    def test_restore_changes_memory_generation(self):
        self.kb.remember('saved','answer')
        original=self.kb.memory_stamp()
        p=self.root/'backup.sqlite'
        backup(self.kb,p)
        restore(self.kb,p,sha256_file(p))
        self.assertNotEqual(self.kb.memory_stamp(),original)
        self.kb.remember('stale','answer',stamp=original)
        self.assertEqual(self.kb.history(),[('saved','answer')])
