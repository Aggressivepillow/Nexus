import json
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from sc_copilot.awareness import MAX_LINE_BYTES
from fixture_log_reader import LogMonitor
from sc_copilot.core import Knowledge
from sc_copilot.crew_peer import dec, identity
from sc_copilot.crew_secure import cipher, generate_key, receive_board
from sc_copilot.settings import DEFAULTS, MAX_SETTINGS_BYTES, load, save
from sc_copilot.sprint import relevant_history

STAMP = b'<2026-12-13T10:00:00Z> '
MARKER = STAMP + b'[CIG] build_version[12345678]'


class ReviewHardeningTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.kb = Knowledge(self.root / 'kb.sqlite')

    def test_strict_snapshot_atomic(self):
        p = self.root / 'snapshot.json'
        p.write_text('{"ships":[{"name":"Gladius"}]}')
        self.kb.ingest(p)
        for invalid in ('NaN', 'Infinity', '-Infinity', '1e999'):
            raw = '{"ships":[{"name":"Arrow","value":'+invalid+'}]}'
            p.write_text(raw)
            with self.assertRaises(ValueError): self.kb.ingest(p)
            self.assertEqual(self.kb.search('Gladius')[0][1], 'Gladius')
        p.write_text('{"ships":[{"name":"Arrow","name":"Gladius"}]}')
        with self.assertRaises(ValueError): self.kb.ingest(p)
        z = self.root / 'snapshot.zip'
        with zipfile.ZipFile(z, 'w') as out:
            out.writestr('sc_absolute_complete_kb.json', '{"ships":[{"name":"bad","value":1e999}]}')
        with self.assertRaises(ValueError): self.kb.ingest(z)
        self.assertEqual(self.kb.search('Gladius')[0][1], 'Gladius')

    def test_oversized_log_line_cannot_become_marker(self):
        p = self.root / 'Game.log'; p.write_bytes(b'')
        mon = LogMonitor(p); mon.poll()
        # A marker at the tail of an oversized unfinished line is not a new line.
        p.write_bytes(b'x' * (MAX_LINE_BYTES+1) + MARKER)
        self.assertEqual(mon.poll(), [])
        self.assertTrue(mon.discard_line)
        with p.open('ab') as f: f.write(b'\n')
        self.assertEqual(mon.poll(), [])
        self.assertIsNone(mon.build)
        with p.open('ab') as f: f.write(MARKER + b'\n')
        self.assertEqual(mon.poll()[0].value, '12345678')

    def test_initial_log_window_discards_unterminated_line(self):
        p = self.root / 'Game.log'; p.write_bytes(b'x' * 300)
        mon = LogMonitor(p, max_read=128); mon.poll()
        self.assertTrue(mon.discard_line)
        with p.open('ab') as f: f.write(MARKER + b'\n')
        self.assertEqual(mon.poll(), [])
        self.assertIsNone(mon.build)

    def test_settings_size_and_depth(self):
        p = self.root / 'settings.json'
        p.write_bytes(b'x' * (MAX_SETTINGS_BYTES+1))
        self.assertEqual(load(p), DEFAULTS)
        p.write_text('[' * 2000 + ']' * 2000)
        self.assertEqual(load(p), DEFAULTS)
        save(p, {'model':'local', 'speak_replies':True})
        self.assertEqual(load(p)['model'], 'local')

    def test_keys_strict_before_network(self):
        private, public = identity(); key = generate_key()
        self.assertEqual(len(dec(private)), 32); self.assertEqual(len(dec(public)), 32)
        for bad in ('!' * 44, 'A' * 44, 'é' * 44, key[:-1]+'A'):
            with self.assertRaises(ValueError): dec(bad)
            with self.assertRaises(ValueError): cipher(bad)
        self.assertIsNotNone(cipher(key))

    def test_group_payload_normalized_and_extra_fields_dropped(self):
        key = generate_key(); now = time.time()
        p = self.root / 'crew.sc-crew'
        body = {'format':'sc-copilot-encrypted-crew-v1','sender':'Crew','created':now,
                'crew':[{'role':' Pilot ', 'player':' Alice ', 'state':'ready','observed':now,'extra':'unused'}]}
        p.write_bytes(cipher(key).encrypt(json.dumps(body).encode()))
        receive_board(self.kb,p,key)
        with self.kb.connect() as db:
            stored=json.loads(db.execute('SELECT body FROM remote_crew').fetchone()[0])
        self.assertEqual(stored,[{'role':'Pilot','player':'Alice','state':'ready','observed':now}])

    def test_bounded_memory_projection_preserves_history(self):
        long_answer='a'*200000
        self.kb.remember('Gladius previous question', long_answer)
        for i in range(4): self.kb.remember('unrelated '+str(i), 'x')
        self.assertEqual(relevant_history(self.kb,'Gladius'), [('Gladius previous question', 'a'*600)])
        with self.kb.connect() as db:
            self.assertEqual(db.execute('SELECT length(answer) FROM history ORDER BY id LIMIT 1').fetchone()[0],len(long_answer))

    def test_restore_rejects_unexpected_trigger(self):
        from sc_copilot.desktop_tools import restore
        from sc_copilot.release import sha256_file
        source = Knowledge(self.root / 'foreign.sqlite')
        with source.connect() as db:
            db.execute('CREATE TRIGGER surprise AFTER INSERT ON history BEGIN DELETE FROM history; END')
        self.kb.remember('q','a')
        with self.assertRaisesRegex(ValueError,'Unexpected executable'):
            restore(self.kb, source.path, sha256_file(source.path))
        self.assertEqual(self.kb.history(), [('q','a')])
        self.assertFalse(list(self.root.glob('pre-restore-*.sqlite')))

    def test_huge_crew_timestamp_rejected(self):
        key = generate_key(); p = self.root / 'crew.sc-crew'
        payload = {'format':'sc-copilot-encrypted-crew-v1','sender':'Crew','created':10**1000,'crew':[]}
        p.write_bytes(cipher(key).encrypt(json.dumps(payload).encode()))
        with self.assertRaises(ValueError): receive_board(self.kb,p,key)
