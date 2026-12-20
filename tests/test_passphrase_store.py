import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import passphrase_store


class PassphraseStoreTests(unittest.TestCase):
    def test_store_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            self.assertEqual(passphrase_store.store_path(p), p / 'telemetry_passphrase.dpapi')

    def test_forget_missing_is_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            passphrase_store.forget(Path(tmp))  # no raise

    @patch('sc_copilot.passphrase_store._dpapi_available', return_value=False)
    def test_protect_raises_off_windows(self, _):
        with self.assertRaises(OSError):
            passphrase_store.protect(b'secret')

    @patch('sc_copilot.passphrase_store.protect')
    @patch('sc_copilot.passphrase_store.unprotect')
    def test_save_load_roundtrip_mocked(self, unprotect, protect):
        protect.side_effect = lambda data: b'PROTECTED:' + data
        unprotect.side_effect = lambda data: data[len(b'PROTECTED:'):]
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            passphrase_store.save(d, 'my-pass-phrase-123')
            self.assertTrue((d / 'telemetry_passphrase.dpapi').is_file())
            loaded = passphrase_store.load(d)
            self.assertEqual(loaded, 'my-pass-phrase-123')
            passphrase_store.forget(d)
            self.assertIsNone(passphrase_store.load(d))

    def test_load_missing_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(passphrase_store.load(Path(tmp)))


if __name__ == '__main__':
    unittest.main()
