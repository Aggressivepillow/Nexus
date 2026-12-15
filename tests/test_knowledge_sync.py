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
