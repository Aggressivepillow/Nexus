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
