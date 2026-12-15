import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.knowledge_sync import TARGETS,group_update,status
from sc_copilot.wiki_refresh import ITEM_GROUPS

class KnowledgeSyncTests(unittest.TestCase):
    def test_groups_and_types(self):
        self.assertEqual(len(ITEM_GROUPS),12)
        self.assertEqual(len([t for t in TARGETS if t.startswith('group:')]),12)
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            calls=[]
            def fetch(category,version,item_group):
                self.assertEqual((category,version,item_group),('items_group','v1','armor'))
                return [{'uuid':'a','name':'A','type':'Armor','version':'v1'},
                        {'uuid':'b','name':'B','type':'Clothing','version':'v1'}]
            def update(kb,target,version,exporter):
                calls.append(target)
                return 'fixture'
            group_update(kb,'armor','v1',fetcher=fetch,updater=update)
            self.assertEqual(calls,['items_Armor','items_Clothing'])
            self.assertIn('ships: 0 rows',status(kb))
    def test_invalid_type_rejects_before_application(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            with self.assertRaises(ValueError):
                group_update(kb,'armor','v1',fetcher=lambda *a,**kw:[{'type':'bad/type'}],
                             updater=lambda *a,**kw:self.fail('unexpected application'))

    def test_detail_recovery_rotates_individual_records(self):
        from sc_copilot.knowledge_sync import detail_recovery
        self.assertEqual(detail_recovery(0,False,True),(0,True))
        self.assertEqual(detail_recovery(0,True,True),(1,True))
        self.assertEqual(detail_recovery(1,True,True),(2,True))
        self.assertEqual(detail_recovery(2,True,False),(0,False))
    def test_probe_limits_batch(self):
        from unittest.mock import patch
        from sc_copilot.knowledge_sync import detail_update
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            with patch('sc_copilot.knowledge_sync.detail_coverage',return_value={'next_ids':['42','43','44']}),patch('sc_copilot.knowledge_sync.export_details') as export:
                detail_update(kb,'comm_links_details','',offset=1,probe=True)
                self.assertEqual(export.call_args.args[2],['42'])
                detail_update(kb,'comm_links_details','')
                self.assertEqual(export.call_args.args[2],['42','43','44'])
