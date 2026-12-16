import unittest
from sc_copilot.index_refresh import merge_index

class BlueprintFreshnessTests(unittest.TestCase):
    def test_partial_refresh_does_not_reassert_old_recipe_fields(self):
        old={'uuid':'a','name':'Fixture','requested_version':'v1','version':'v1','ingredients':[{'name':'Material','quantity':2,'unit':'kg'}]}
        earlier={**old,'requested_version':'v0','version':'v0'}
        fresh={'uuid':'a','name':'Fixture','requested_version':'v1','version':'v1'}
        result,_=merge_index('blueprints_index',[old,earlier],[fresh],'v1')
        self.assertIsNone(result[0]['ingredients'])
        self.assertEqual(result[1],earlier)
        self.assertEqual(merge_index('blueprints_index',[old,earlier],result,'v1')[0],result)
