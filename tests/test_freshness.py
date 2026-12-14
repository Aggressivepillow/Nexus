import json
import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.desktop_tools import dashboard
from sc_copilot.freshness import market
from sc_copilot.community_cache import save_quotes

class FreshnessTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite')

    def test_local_version_coverage(self):
        with self.kb.connect() as db:
            for category,name,version in [('ships','A','v1'),('ships','B','v2'),('creatures','C','Unknown')]:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,name,'{}','fixture',version))
        _,rows=dashboard(self.kb,'Knowledge freshness')
        by_category={r[0]:r for r in rows}
        self.assertEqual(by_category['ships'][1:4],(2,2,0))
        self.assertEqual(by_category['creatures'][1:4],(1,0,1))
        self.assertEqual(by_category['ships'][4],'Not recorded')

    def test_market_retrieval_and_observation_ages_distinct(self):
        now=time.time()
        _,rows=dashboard(self.kb,'Market freshness')
        self.assertEqual(rows,[])
        for name,fetched,observed in [('Gold',now-60,now-7200),('Laranite',now-7200,now+60)]:
            save_quotes(self.kb,name,[{'commodity_name':name,'terminal_name':'A','game_version':'v1','price_buy':10,'date_modified':observed}],now=fetched)
        with self.kb.connect() as db:_,rows=market(db,now)
        records={r[0]:r for r in rows}
        self.assertEqual(records['Gold'][1:3],('1.0 min','Within retrieval TTL'))
        self.assertEqual(records['Gold'][5],'120.0 min')
        self.assertEqual(records['Laranite'][2],'Expired / invalid')
        self.assertEqual(records['Laranite'][6],1)
