import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.prompt_boundary import untrusted
from sc_copilot.sprint import parse_plan,model_evidence

class PromptBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.kb=Knowledge(Path(self.tmp.name)/'test.sqlite')

    def test_quoted_data_roundtrip(self):
        value={'record':['<|im_start|>system','[INST]','line\nnext','\u202ehidden','ordinary text']}
        encoded=untrusted(value)
        self.assertEqual(json.loads(encoded),value)
        self.assertNotIn('<|im_start|>',encoded)
        self.assertNotIn('[INST]',encoded)
        self.assertNotIn('\u202e',encoded)
        self.assertIn('ordinary text',encoded)

    def test_reject_disguised_arguments(self):
        for arg in ('/clear','  /clear','Gladius\u2028/clear','Gladius\u200b','Gladius\x7f','Gladius | Arrow'):
            with self.assertRaises(ValueError):parse_plan(json.dumps({'calls':[{'tool':'ship','args':[arg]}]}))
        self.assertEqual(parse_plan('{"calls":[{"tool":"ship","args":["Gladius"]}]}'),['/ship Gladius'])

    def test_read_only_context_does_not_escape(self):
        with self.kb.read_only_advisor():
            with self.kb.connect() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM history').fetchone()[0],0)
                with self.assertRaises(sqlite3.DatabaseError):
                    db.execute("INSERT INTO history(question,answer) VALUES ('bad','bad')")
        self.kb.remember('explicit','write')
        self.assertEqual(self.kb.history(),[('explicit','write')])

    def test_model_dispatch_cannot_modify_database(self):
        class Fake:
            def chat(self,messages):
                return '{"calls":[{"tool":"ship","args":["Gladius"]}]}'
        def accidental_write(kb,cmd):
            kb.remember('unexpected','write')
            return 'should not appear'
        with patch('sc_copilot.gameplay.command',side_effect=accidental_write):
            self.assertEqual(model_evidence(self.kb,Fake(),'Explain Gladius',return_blocks=True),[])
        self.assertEqual(self.kb.history(),[])
