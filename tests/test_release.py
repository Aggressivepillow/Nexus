import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.release import version_tuple, release_status, sha256_file, verify_snapshot, diagnostic_report

class ReleaseTests(unittest.TestCase):
    def test_versions(self):
        self.assertGreater(version_tuple('v0.10.0'),version_tuple('0.7.0'))
        with self.assertRaises(ValueError):version_tuple('0.8.0-beta')
    def test_release(self):
        self.assertIn('newer',release_status({'tag_name':'v99.0.0'}))
        self.assertIn('No newer',release_status({'tag_name':'v0.8.0'}))
        with self.assertRaises(ValueError):release_status({'tag_name':'v9.0.0','prerelease':True})
    def test_untrusted_release_url(self):
        self.assertNotIn('evil.invalid',release_status({'tag_name':'v1.0.0','html_url':'https://evil.invalid'}))
    def test_hash(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'snapshot.json';path.write_bytes(b'{}')
            verify_snapshot(path,sha256_file(path))
            with self.assertRaises(ValueError):verify_snapshot(path,'0'*64)
            with self.assertRaises(ValueError):verify_snapshot(path,'not a hash')
    def test_diagnostics(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'private.sqlite');kb.remember('private question','private answer')
            report=diagnostic_report(kb)
            self.assertTrue(report['database_ok']);self.assertNotIn('private',str(report));self.assertNotIn(d,str(report))
    def test_verified_import_rollback(self):
        from sc_copilot.release import import_verified_snapshot
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite');p=Path(d)/'snapshot.json'
            p.write_text('{"ships":[{"name":"Gladius"}]}')
            self.assertEqual(import_verified_snapshot(kb,p,sha256_file(p)),1)
            p.write_text('{"ships":[{"name":"Arrow"}]}')
            with self.assertRaises(ValueError):import_verified_snapshot(kb,p,'0'*64)
            self.assertEqual(kb.search('Gladius')[0][1],'Gladius')
            p.write_text('{"ships":[null]}')
            with self.assertRaises(ValueError):import_verified_snapshot(kb,p,sha256_file(p))
            self.assertEqual(kb.search('Gladius')[0][1],'Gladius')
    def test_ollama_response_limits(self):
        from unittest.mock import patch, MagicMock
        from sc_copilot.core import Ollama, NoRedirect
        response=MagicMock(); response.__enter__.return_value=response
        opener=MagicMock();opener.open.return_value=response
        messages=[{'role':'user','content':'fixture question'}]
        with patch('sc_copilot.core.urllib.request.build_opener',return_value=opener) as build:
            with self.assertRaises(ValueError):Ollama().chat([])
            build.assert_not_called()
            response.read.return_value=b'x'*(2*1024*1024+1)
            with self.assertRaises(ValueError):Ollama().chat(messages)
            self.assertIsInstance(build.call_args.args[1],NoRedirect)
            response.read.return_value=b'{"message":null}'
            with self.assertRaises(ValueError):Ollama().chat(messages)
            response.read.return_value=b'{"message":{"content":"ok"}}'
            self.assertEqual(Ollama().chat(messages),'ok')

    def test_local_model_name_guard(self):
        from sc_copilot.core import validate_local_model
        for model in ('qwen2.5:3b','nomic-embed-text','namespace/local-model:latest'):
            self.assertEqual(validate_local_model(model),model)
        for model in ('model:cloud','model:120b-cloud','model:CLOUD','cloud/model','https://example.com/model','bad model',''):
            with self.assertRaises(ValueError):validate_local_model(model)

    def test_cloud_model_never_reaches_transport(self):
        from sc_copilot.core import Ollama
        from sc_copilot.acquisition import model_readiness
        from unittest.mock import patch
        with patch('sc_copilot.core.urllib.request.build_opener') as transport:
            with self.assertRaises(ValueError):Ollama('model:cloud').chat([{'role':'user','content':'private fixture'}])
            with self.assertRaises(ValueError):model_readiness('model:cloud')
            transport.assert_not_called()

    def test_update_notification_boundaries(self):
        from sc_copilot.release import newer_release_tag,release_check_delay,UPDATE_INTERVAL,UPDATE_RETRY
        report=release_status({'tag_name':'v99.0.0','html_url':'https://evil.invalid'})
        self.assertEqual(newer_release_tag(report),'v99.0.0')
        self.assertEqual(release_check_delay(report),UPDATE_INTERVAL)
        self.assertIsNone(newer_release_tag(report.replace('github.com','evil.invalid')))
        self.assertIsNone(newer_release_tag(release_status({'tag_name':'v0.8.0'})))
        self.assertEqual(release_check_delay('No published stable release found (or repository is unavailable).'),UPDATE_RETRY)
        self.assertEqual(release_check_delay('Release check unavailable (HTTP 403).'),UPDATE_RETRY)

    def test_personal_storage_diagnostics_do_not_disclose_retired_content(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            with kb.connect() as db:
                db.execute('CREATE TABLE signed_peers(body TEXT)')
                db.execute('INSERT INTO signed_peers VALUES (?)',('fixture-sensitive-peer-content',))
            report=diagnostic_report(kb)
            self.assertEqual(report['retired_peer_record_counts'],{'signed_peers':1})
            self.assertFalse(report['app_database_encrypted'])
            self.assertNotIn('fixture-sensitive-peer-content',str(report))
