import json
import tempfile
import unittest
from pathlib import Path
from scripts.artifact_manifest import create,verify,NAME
from scripts.installed_payload import verify_payload

class InstallerIntegrityTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.package=root/'package';self.installed=root/'installed'
        for directory in (self.package,self.installed):
            directory.mkdir()
            (directory/'_internal').mkdir()
            (directory/'SC-CoPilot.exe').write_bytes(b'executable')
            (directory/'_internal'/'module.dll').write_bytes(b'library')

    def test_installed_payload_matches_with_uninstaller(self):
        (self.installed/'unins000.exe').write_bytes(b'uninstaller')
        self.assertEqual(verify_payload(self.package,self.installed),2)

    def test_missing_or_changed_payload_rejected(self):
        file=self.installed/'_internal'/'module.dll'
        file.write_bytes(b'altered')
        with self.assertRaisesRegex(ValueError,'1 changed'):verify_payload(self.package,self.installed)
        file.unlink()
        with self.assertRaisesRegex(ValueError,'1 missing'):verify_payload(self.package,self.installed)

    def test_manifest_rejects_noninteger_size(self):
        (self.package/'single').write_bytes(b'x')
        create(self.package)
        manifest=self.package/NAME
        payload=json.loads(manifest.read_text())
        for value in (True,1.0):
            payload['files']['single']['size']=value
            manifest.write_text(json.dumps(payload))
            with self.assertRaisesRegex(ValueError,'Invalid artifact manifest file entry'):verify(self.package)

    def test_manifest_rejects_invalid_digest(self):
        create(self.package)
        manifest=self.package/NAME
        payload=json.loads(manifest.read_text())
        payload['files']['SC-CoPilot.exe']['sha256']='invalid'
        manifest.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError,'Invalid artifact manifest file entry'):verify(self.package)
