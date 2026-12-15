import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.wiki_refresh import export_categories_delta,export_vehicle_delta,fetch_category
from sc_copilot.reconciliation import reconcile
from sc_copilot.provider_probe import probe
from sc_copilot.delta import apply_delta

class Opener:
    def __init__(self,rows):self.rows=rows
    def open(self,request,timeout):
        return io.BytesIO(json.dumps({'data':self.rows,'meta':{'total':len(self.rows),'last_page':1,'current_page':1}}).encode())

class RefreshPreservationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.kb=Knowledge(self.root/'db.sqlite')
        self.old=[dict(uuid='A',name='Historical',version='v1',ports=[]),
                  dict(uuid='B',name='Absent',version='v2',ports=[]),
                  dict(uuid='A',name='Current',version='v2',ports=[],local='keep')]
        self.new=dict(uuid='A',name='Updated',version='v2',ports=[])
        with self.kb.connect() as db:
            for r in self.old:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',r['name'],json.dumps(r),'fixture',r['version']))
    def test_legacy_vehicle_refresh_retains_history_and_missing(self):
        p=self.root/'proposal.json'
        report=export_vehicle_delta(self.kb,'v2',p,opener=Opener([self.new]))
        self.assertIn('not_returned=1',report)
        rows=json.loads(p.read_text())['categories']['ships']['records']
        self.assertIn(self.old[0],rows);self.assertIn(self.old[1],rows)
        self.assertIn({**self.old[2],**self.new},rows)
        self.assertFalse(self.kb.search('Updated'))
        apply_delta(self.kb,p,hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertTrue(self.kb.search('Historical'))
        self.assertTrue(self.kb.search('Absent'))
    def test_category_refresh_and_noop(self):
        p=self.root/'proposal.json'
        export_categories_delta(self.kb,['ships'],'v2',p,opener=Opener([self.new]))
        apply_delta(self.kb,p,hashlib.sha256(p.read_bytes()).hexdigest())
        q=self.root/'noop.json'
        self.assertIn('no file written',export_categories_delta(self.kb,['ships'],'v2',q,opener=Opener([self.new])))
        self.assertFalse(q.exists())
    def test_duplicate_case_and_conflicting_version_tags(self):
        for row in ({**self.new,'uuid':'a'},{**self.new,'uuid':'B','game_version':'v1'}):
            with self.assertRaises(ValueError):fetch_category('ships','v2',opener=Opener([self.new,row]),pause=0)
            with self.assertRaises(ValueError):reconcile(self.old,[self.new,row],'ships','v2')
        with self.assertRaises(ValueError):reconcile(self.old,[{**self.new,'uuid':'a'}],'ships','v2')
    def test_probe_rejects_contradictory_versions(self):
        with self.assertRaises(ValueError):probe('ships','v2',opener=Opener([{**self.new,'game_version':'v1'}]))
