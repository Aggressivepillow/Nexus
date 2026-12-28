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
            with patch('sc_copilot.knowledge_sync.detail_coverage',return_value={'next_ids':['42','43','44']}),patch('sc_copilot.knowledge_sync.update_articles',return_value=('saved',{})) as export:
                detail_update(kb,'comm_links_details','',offset=1,probe=True)
                self.assertEqual(export.call_args.args[1],['42'])
                detail_update(kb,'comm_links_details','')
                self.assertEqual(export.call_args.args[1],['42','43','44'])

    def test_saved_data_is_not_downloaded_again(self):
        from unittest.mock import patch
        from sc_copilot.knowledge_sync import detail_update,step,outcome_kind
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            with patch('sc_copilot.knowledge_sync.detail_coverage',return_value={'indexed':3,'missing':0,'next_ids':[]}),patch('sc_copilot.knowledge_sync.update_articles',return_value=('saved',{})) as export:
                self.assertIn('already saved',detail_update(kb,'comm_links_details',''));export.assert_not_called()
            with patch('sc_copilot.knowledge_sync.discover_default_version',return_value='v1'),patch('sc_copilot.knowledge_sync.run',return_value='fresh') as fetch:
                report,_=step(kb,'ships',saved_for='v1');fetch.assert_not_called()
                self.assertIn('not downloaded again',report);self.assertEqual(outcome_kind('ships',report),'completed acquisition')
                step(kb,'ships',saved_for='v0');step(kb,'ships');self.assertEqual(fetch.call_count,2)

    def test_saved_lore_articles_are_read_again_after_a_month(self):
        import json,time
        from unittest.mock import patch
        from sc_copilot.knowledge_sync import detail_update
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite');now=int(time.time())
            with kb.connect() as db:
                for ident,age in (('1',40),('2',5),('3',60)):
                    db.executemany("INSERT INTO records(category,name,body,source,version) VALUES (?,?,?,'test','Unknown')",
                        [('comm_links_index','i'+ident,json.dumps({'id':ident})),('comm_links_details','d'+ident,json.dumps({'id':ident,'retrieved_at':now-age*86400}))])
            with patch('sc_copilot.knowledge_sync.detail_coverage',return_value={'indexed':3,'covered':3,'missing':0,'next_ids':[]}),patch('sc_copilot.knowledge_sync.update_articles',return_value=('saved',{})) as export:
                detail_update(kb,'comm_links_details','')
            self.assertEqual(export.call_args.args[1],['3','1'])

    def test_independent_deadlines_and_fairness(self):
        from sc_copilot.knowledge_sync import next_target,cadence,outcome_delay
        deadlines={target:1000 for target in TARGETS}
        deadlines['market']=10
        self.assertEqual(next_target(deadlines,100,0)[1],'market')
        self.assertIsNone(next_target(deadlines,1,0))
        deadlines['ships']=10
        market_pos=TARGETS.index('market')
        self.assertEqual(next_target(deadlines,100,market_pos)[1],'market')
        self.assertEqual(next_target(deadlines,100,market_pos+1)[1],'ships')
        self.assertEqual(cadence('market'),1800)
        self.assertEqual(cadence('comm_links_details'),900)
        self.assertEqual(cadence('lifeforms'),7*86400);self.assertEqual(cadence('comm_links_index'),7*86400)
        self.assertEqual(outcome_delay('ships','Scheduled refresh deferred: cooldown'),900)
        self.assertEqual(outcome_delay('ships','Operation failed: error'),1800)
        self.assertEqual(outcome_delay('market','provider rate limited'),900)
        self.assertEqual(outcome_delay('market','refresh failed (ValueError)'),1800)

    def test_freshness_outcomes_and_scope(self):
        from sc_copilot.knowledge_sync import outcome_kind,freshness_label,versioned_targets
        self.assertEqual(outcome_kind('market','7/8 commodities refreshed.'),'partial batch')
        self.assertEqual(outcome_kind('market','8/8 commodities refreshed.'),'completed batch')
        self.assertEqual(outcome_kind('market','0/8 commodities refreshed.'),'failed')
        self.assertEqual(outcome_kind('comm_links_details','No indexed details available; index coverage incomplete.'),'no index')
        self.assertEqual(outcome_kind('ships','Operation failed: ValueError'),'failed')
        self.assertEqual(freshness_label('ships',100,99,'v1','v2'),'older or unknown requested scope')
        self.assertEqual(freshness_label('market',100,0,'','v2'),'no successful acquisition recorded')
        self.assertEqual(freshness_label('market',100,99,'market batch','v2'),'recent successful batch')
        self.assertNotIn('market',versioned_targets())
        self.assertNotIn('lifeforms',versioned_targets())
        self.assertIn('blueprints_index',versioned_targets())
