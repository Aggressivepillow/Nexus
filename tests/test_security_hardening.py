import json
import tempfile
import time
import unittest
from pathlib import Path
from scripts.artifact_manifest import create,verify,NAME
from sc_copilot.core import Knowledge
from sc_copilot.crew_peer import purge_expired
from sc_copilot.crew_secure import TTL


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

    def test_expired_peer_purge_preserves_active_and_local(self):
        kb=Knowledge(self.root/'knowledge.sqlite')
        now=time.time()
        with kb.connect() as db:
            db.execute('CREATE TABLE signed_peers(fingerprint TEXT PRIMARY KEY,sender TEXT,created REAL,body TEXT)')
            db.execute('CREATE TABLE peer_objectives(fingerprint TEXT PRIMARY KEY,created REAL,body TEXT)')
            db.execute('CREATE TABLE remote_crew(sender TEXT PRIMARY KEY,created REAL,body TEXT)')
            for ident,stamp in [('old',now-TTL-10),('active',now)]:
                db.execute('INSERT INTO signed_peers VALUES (?,?,?,?)',(ident,ident,stamp,'[]'))
                db.execute('INSERT INTO peer_objectives VALUES (?,?,?)',(ident,stamp,'[]'))
                db.execute('INSERT INTO remote_crew VALUES (?,?,?)',(ident,stamp,'[]'))
            db.execute("CREATE TABLE plan_crew(role TEXT PRIMARY KEY,player TEXT)")
            db.execute("INSERT INTO plan_crew VALUES ('Pilot','Local')")
        report=purge_expired(kb)
        self.assertIn('1 signed boards, 1 group-key boards, 1 objective snapshots',report)
        with kb.connect() as db:
            self.assertEqual(db.execute('SELECT fingerprint FROM signed_peers').fetchall(),[('active',)])
            self.assertEqual(db.execute('SELECT fingerprint FROM peer_objectives').fetchall(),[('active',)])
            self.assertEqual(db.execute('SELECT sender FROM remote_crew').fetchall(),[('active',)])
            self.assertEqual(db.execute('SELECT player FROM plan_crew').fetchall(),[('Local',)])

    def test_expired_purge_empty_database(self):
        kb=Knowledge(self.root/'knowledge.sqlite')
        self.assertIn('0 signed boards, 0 group-key boards, 0 objective snapshots',purge_expired(kb))
