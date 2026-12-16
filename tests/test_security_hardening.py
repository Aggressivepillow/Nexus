import json
import tempfile
import time
import unittest
from pathlib import Path
from scripts.artifact_manifest import create,verify,NAME
from sc_copilot.core import Knowledge


class SecurityHardeningTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def test_artifact_exact_inventory(self):
        (self.root/'app').mkdir()
        file=self.root/'app'/'example.exe'
        file.write_bytes(b'fixture')
        self.assertEqual(create(self.root),1)
        self.assertEqual(verify(self.root),1)
        file.write_bytes(b'altered')
        with self.assertRaises(ValueError):verify(self.root)
        file.write_bytes(b'fixture')
        (self.root/'extra.txt').write_text('extra')
        with self.assertRaises(ValueError):verify(self.root)
        (self.root/'extra.txt').unlink()
        file.unlink()
        with self.assertRaises(ValueError):verify(self.root)

    def test_manifest_paths_not_dereferenced(self):
        (self.root/'data').write_bytes(b'fixture')
        create(self.root)
        manifest=self.root/NAME
        payload=json.loads(manifest.read_text())
        payload['files']['../outside']=payload['files'].pop('data')
        manifest.write_text(json.dumps(payload))
        with self.assertRaises(ValueError):verify(self.root)

    def test_expired_purge_empty_database(self):
        kb=Knowledge(self.root/'knowledge.sqlite')
        self.assertIn('0 signed boards, 0 group-key boards, 0 objective snapshots',purge_expired(kb))
