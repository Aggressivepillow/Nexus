import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge, answer, log_tail

class Fake:
    def chat(self,messages):
        assert 'Gladius' in messages[-1]['content']
        return 'Gladius [1]'
class Offline:
    def chat(self,messages): raise OSError('offline')
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.p=Path(self.temp.name)
        self.kb=Knowledge(self.p/'kb.sqlite'); self.file=self.p/'data.json'
        self.file.write_text(json.dumps({'ships':[{'name':'Gladius','cargo_capacity':0,'version':'test'}]})); self.kb.ingest(self.file)
    def tearDown(self): self.temp.cleanup()
    def test_search(self): self.assertEqual(self.kb.search('tell me about Gladius')[0][1],'Gladius')
    def test_answer(self): self.assertIn('Gladius [1]',answer('Gladius',self.kb,Fake())); self.assertEqual(len(self.kb.history()),1)
    def test_offline(self): self.assertIn('Offline search results',answer('Gladius',self.kb,Offline()))
    def test_import_rollback(self):
        self.file.write_text('{"ships":[null]}')
        with self.assertRaises(ValueError): self.kb.ingest(self.file)
        self.assertEqual(len(self.kb.search('Gladius')),1)
    def test_log(self):
        self.file.write_bytes(b'0123456789'); self.assertEqual(log_tail(self.file,4),'6789')
    def test_clear(self): self.kb.remember('a','b'); self.kb.clear_history(); self.assertEqual(self.kb.history(),[])
