import unittest
from unittest.mock import patch
from sc_copilot.scheduled_refresh import validate,export


class ScheduledRefreshTests(unittest.TestCase):
    def test_category_and_version_validation(self):
        self.assertEqual(validate(' lifeforms ',' '),('lifeforms',''))
        self.assertEqual(validate('items_Shield','4.10.3-LIVE.12345'),('items_Shield','4.10.3-LIVE.12345'))
        for category,version in [('lifeforms','v1'),('galactapedia_index','v1'),('ships',''),('commodities_index',''),('https://example.org','v1'),('items_../a','v1')]:
            with self.assertRaises(ValueError):validate(category,version)

    def test_dispatch_is_proposal_only(self):
        kb=object()
        with patch('sc_copilot.lifeform_index.export',return_value='archive') as run:
            self.assertEqual(export(kb,'lifeforms','','out.json'),'archive')
            run.assert_called_once_with(kb,'out.json')
        with patch('sc_copilot.index_refresh.export_index',return_value='index') as run:
            self.assertEqual(export(kb,'commodities_index','v1','out.json'),'index')
            run.assert_called_once_with(kb,'commodities_index','v1','out.json')
        with patch('sc_copilot.reconciliation.export',return_value='patch') as run:
            self.assertEqual(export(kb,'ships','v1','out.json'),'patch')
            run.assert_called_once_with(kb,['ships'],'v1','out.json')


    def test_mixed_batch_validation(self):
        from sc_copilot.scheduled_refresh import validate_batch
        self.assertEqual(validate_batch('ships, lifeforms','v1'),(('ships','v1'),('lifeforms','')))
        self.assertEqual(validate_batch('lifeforms,comm_links_index',''),(('lifeforms',''),('comm_links_index','')))
        for category,version in [('ships,ships','v1'),('ships,lifeforms',''),('lifeforms','v1'),('ships,','v1')]:
            with self.assertRaises(ValueError):validate_batch(category,version)

    def test_batch_atomicity_and_review_only(self):
        import tempfile,json,hashlib
        from pathlib import Path
        from sc_copilot.core import Knowledge
        from sc_copilot.delta import fingerprint,apply_delta
        from sc_copilot.scheduled_refresh import export_batch
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            path=Path(folder)/'batch.json'
            def exporter(kb,category,version,proposal):
                if category=='lifeforms':
                    cats=['creatures','npcs']
                else:cats=[category]
                with kb.connect() as db:
                    data={c:{'base_sha256':fingerprint(db,c),'records':[{'name':c}]} for c in cats}
                proposal.write_text(json.dumps({'format':'sc-copilot-category-delta-v1','categories':data}),encoding='utf-8')
                return 'fixture'
            def failure(kb,category,version,proposal):
                if category=='lifeforms':raise ValueError('fixture failure')
                return exporter(kb,category,version,proposal)
            with self.assertRaises(ValueError):export_batch(kb,'ships,lifeforms','v1',path,exporter=failure)
            self.assertFalse(path.exists())
            self.assertIn('3 categories',export_batch(kb,'ships,lifeforms','v1',path,exporter=exporter))
            with kb.connect() as db:self.assertEqual(db.execute('SELECT count(*) FROM records').fetchone()[0],0)
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(apply_delta(kb,path,digest),3)
            with self.assertRaises(ValueError):export_batch(kb,'ships,lifeforms','v1',path,exporter=exporter)
