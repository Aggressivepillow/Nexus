import json
import tempfile
import unittest
from pathlib import Path
from scripts.artifact_manifest import create,verify
from scripts.historical_installer import verify_installer,COMMIT,RUN,INSTALLER,INFO

class HistoricalInstallerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        (self.root/'installer').mkdir()
        (self.root/INSTALLER).write_bytes(b'synthetic installer')
        (self.root/INFO).write_text(json.dumps({'commit':COMMIT,'run_id':RUN,'version':'0.8.0'}),encoding='utf-8')
        (self.root/'portable').mkdir()
        (self.root/'portable'/'.hidden').write_bytes(b'fixture')
        create(self.root)

    def test_portable_omission_does_not_validate_full_artifact(self):
        (self.root/'portable'/'.hidden').unlink()
        with self.assertRaisesRegex(ValueError,'1 missing'):verify(self.root)
        self.assertEqual(verify_installer(self.root), (self.root/INSTALLER).resolve())

    def test_changed_installer_and_metadata_rejected(self):
        p=self.root/INSTALLER
        original=p.read_bytes();p.write_bytes(b'x'*len(original))
        with self.assertRaisesRegex(ValueError,'digest mismatch'):verify_installer(self.root)
        p.write_bytes(original)
        (self.root/INFO).write_text('{}',encoding='utf-8')
        with self.assertRaises(ValueError):verify_installer(self.root)

    def test_wrong_run_rejected_even_with_matching_manifest(self):
        (self.root/INFO).write_text(json.dumps({'commit':COMMIT,'run_id':'1','version':'0.8.0'}),encoding='utf-8')
        (self.root/'artifact-manifest.json').unlink()
        create(self.root)
        with self.assertRaisesRegex(ValueError,'build identity'):verify_installer(self.root)
