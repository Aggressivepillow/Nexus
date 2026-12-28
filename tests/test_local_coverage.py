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
        def fetch(category,ident,**kwargs):
            return {'id':ident,'title':'New','detail':{'id':ident}}
        with patch('sc_copilot.comm_link_sync.fetch_detail',side_effect=fetch) as request,patch('sc_copilot.comm_link_sync.time.sleep'):
            report=detail_update(self.kb,'comm_links_details','')
            self.assertEqual([c.args[1] for c in request.call_args_list],list('12345678'))
        self.assertIn('9/10',report)
        self.assertEqual(outcome_delay('comm_links_details',report),300)
        self.assertEqual(outcome_delay('comm_links_details','Operation failed: timeout'),1800)
        self.assertEqual(outcome_delay('comm_links_details','Scheduled refresh deferred'),900)

    def articles(self):
        for i in range(4):self.add('comm_links_index',dict(id=i))
        for i in (0,1):self.add('comm_links_details',dict(id=i,title='Original',detail=dict(id=i)))

    def saved(self):
        with self.kb.connect() as db:
            return db.execute("SELECT rowid,name,body FROM records WHERE category='comm_links_details' ORDER BY rowid").fetchall()

    def test_archive_can_exceed_transfer_limit_with_selective_rollback(self):
        from sc_copilot.comm_link_sync import update
        from sc_copilot.knowledge_history import rollback_latest
        self.articles()
        before=self.saved()
        rows=[dict(id=i,title='New',detail=dict(id=i)) for i in (1,2)]
        with patch('sc_copilot.provider_details.LIMIT',120),patch('sc_copilot.comm_link_sync.fetch_detail',side_effect=rows):
            _,after=update(self.kb,['1','2'],pause=0)
            self.assertEqual(after['covered'],3)
        self.assertEqual(self.saved()[0],before[0])
        with self.kb.connect() as db:
            saved=json.loads(db.execute('SELECT previous FROM knowledge_undo').fetchone()[0])
            self.assertEqual(len(saved['rows']),1)
        rollback_latest(self.kb)
        self.assertEqual([r[1:] for r in self.saved()],[r[1:] for r in before])

    def test_incomplete_or_invalid_batch_leaves_existing_records(self):
        from sc_copilot.comm_link_sync import update
        self.articles()
        before=self.saved()
        row=dict(id=2,title='A',detail=dict(id=2))
        for bad in (ValueError('bad response'),row):
            with patch('sc_copilot.comm_link_sync.fetch_detail',side_effect=[row,bad]),self.assertRaises(ValueError):
                update(self.kb,['2','3'],pause=0)
            self.assertEqual(self.saved(),before)
        for guard in (patch('sc_copilot.comm_link_sync.integrity_gate',side_effect=ValueError),patch('sc_copilot.comm_link_sync.LIMIT',2)):
            with guard,patch('sc_copilot.comm_link_sync.fetch_detail',return_value=row),self.assertRaises(ValueError):
                update(self.kb,['2'])
            self.assertEqual(self.saved(),before)

    def test_concurrent_change_blocks_write(self):
        from sc_copilot.comm_link_sync import update
        self.articles()
        def fetch(*args,**kwargs):
            self.add('comm_links_details',dict(id=3,detail=dict(id=3)))
            return dict(id=2,title='A',detail=dict(id=2))
        with patch('sc_copilot.comm_link_sync.fetch_detail',side_effect=fetch),self.assertRaisesRegex(ValueError,'changed'):
            update(self.kb,['2'])
        self.assertEqual(len(self.saved()),3)

    def test_probe_continues_missing_records_then_finishes(self):
        self.articles()
        rows=[dict(id=i,title='New',detail=dict(id=i)) for i in (2,3)]
        with patch('sc_copilot.comm_link_sync.fetch_detail',side_effect=rows):
            report=detail_update(self.kb,'comm_links_details','',probe=True)
            self.assertIn('3/4',report)
            self.assertEqual(outcome_delay('comm_links_details',report),300)
            self.assertIn('4/4',detail_update(self.kb,'comm_links_details',''))

    def test_unindexed_or_invalid_batch_never_connects(self):
        from sc_copilot.comm_link_sync import update
        with patch('sc_copilot.comm_link_sync.fetch_detail') as fetch:
            for ids in ([],['123'],['1','1'],['bad'],list('012345678')):
                with self.assertRaises(ValueError):update(self.kb,ids)
            fetch.assert_not_called()
