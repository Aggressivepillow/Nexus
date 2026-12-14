import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from sc_copilot.core import Knowledge
from sc_copilot.desktop_tools import validate_db,recovery_copy
from sc_copilot.release import sha256_file
from sc_copilot.intelligence import preferences


class RecoverySchemaTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.kb=Knowledge(self.root/'live.sqlite')

    def test_legacy_core_database_recovery_and_session_upgrade(self):
        old=self.root/'legacy.sqlite';recovered=self.root/'recovered.sqlite'
        with closing(sqlite3.connect(old)) as db:
            with db:
                db.execute('CREATE VIRTUAL TABLE records USING fts5(category, name, body, source UNINDEXED, version UNINDEXED)')
                db.execute('CREATE TABLE history (id INTEGER PRIMARY KEY, question TEXT, answer TEXT)')
                db.execute("INSERT INTO history(question,answer) VALUES ('old question','old answer')")
                db.execute("INSERT INTO records VALUES ('ships','Fixture','{}','fixture','v1')")
            validate_db(db)
        self.assertIn('Live database unchanged',recovery_copy(self.kb,old,sha256_file(old),recovered))
        upgraded=Knowledge(recovered)
        self.assertEqual(upgraded.history(),[('old question','old answer')])
        self.assertEqual(len(upgraded.search('Fixture')),1)
        upgraded.new_session()
        self.assertEqual(upgraded.recent_context(),[])
        preferences(upgraded,'private','on')
        upgraded.remember('private','not stored')
        self.assertEqual(len(upgraded.history()),1)
        self.assertEqual(self.kb.history(),[])

    def test_unexpected_virtual_table_rejected(self):
        with self.kb.connect() as db:
            db.execute('CREATE VIRTUAL TABLE /* alternate syntax */ extra USING fts5(body)')
            with self.assertRaisesRegex(ValueError,'Unexpected executable'):validate_db(db)

    def test_privacy_table_schema_rejected(self):
        with self.kb.connect() as db:
            db.execute('CREATE TABLE preferences (key TEXT, value TEXT)')
            with self.assertRaisesRegex(ValueError,'preferences'):validate_db(db)

    def test_invalid_private_value_rejected(self):
        preferences(self.kb,'private','on')
        with self.kb.connect() as db:
            db.execute("UPDATE preferences SET value='invalid' WHERE key='private'")
            with self.assertRaisesRegex(ValueError,'privacy preference'):validate_db(db)

    def test_generated_column_and_invalid_scope_rejected(self):
        with self.kb.connect() as db:
            db.execute('DROP TABLE conversation_scope')
            db.execute('CREATE TABLE conversation_scope (id INTEGER PRIMARY KEY, floor INTEGER GENERATED ALWAYS AS (0) STORED)')
            with self.assertRaisesRegex(ValueError,'conversation_scope'):validate_db(db)
            db.execute('DROP TABLE conversation_scope')
            db.execute('CREATE TABLE conversation_scope (id INTEGER PRIMARY KEY, floor INTEGER)')
            db.execute('INSERT INTO conversation_scope VALUES (1,-1)')
            with self.assertRaisesRegex(ValueError,'conversation scope'):validate_db(db)
