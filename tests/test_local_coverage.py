import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.knowledge_sync import status, detail_update, outcome_delay

class AuditTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.kb=Knowledge(Path(tmp.name)/'fixture.sqlite')

    def add(self,category,row):
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,'Fixture',json.dumps(row),'fixture','Unknown'))

    def test_versions_and_archives(self):
        for v in ('v1','v2'):
            self.add('commodities_index',{'uuid':'same','requested_version':v})
        self.add('commodities_details',{'uuid':'same','requested_version':'v1','detail':{'uuid':'same'}})
        self.add('comm_links_index',{'id':42})
        self.add('extra',{'id':1})
        with patch('urllib.request.build_opener',side_effect=AssertionError):
            report=status(self.kb)
        self.assertIn('commodities_details [v1]: 1/1',report)
        self.assertIn('commodities_details [v2]: 0/1',report)
        self.assertIn('Requested version only: 1',report)
        self.assertIn("Missing ID sample: '42'",report)
        self.assertIn('extra: 1 rows',report)

    def test_duplicate_and_empty(self):
        self.assertIn('index unavailable',status(self.kb))
        for _ in range(2):self.add('comm_links_index',{'id':42})
        self.assertIn('coverage validation failed',status(self.kb))

    def test_backfill_rechecks_progress(self):
        for n in range(10):self.add('comm_links_index',{'id':n})
        self.add('comm_links_details',{'id':0,'detail':{'id':0}})
        def commit(kb,target,path,gate):
            for i in range(1,9):self.add(target,{'id':i,'detail':{'id':i}})
            return 'Saved.'
        with patch('sc_copilot.knowledge_sync.export_details') as export,patch('sc_copilot.knowledge_sync.apply_internal',commit):
            report=detail_update(self.kb,'comm_links_details','')
            self.assertEqual(export.call_args.args[2],list('12345678'))
        self.assertIn('9/10',report)
        self.assertEqual(outcome_delay('comm_links_details',report),300)
        self.assertEqual(outcome_delay('comm_links_details','Operation failed: timeout'),1800)
        self.assertEqual(outcome_delay('comm_links_details','Scheduled refresh deferred'),900)
