import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.community_cache import save_quotes
from sc_copilot.market_history import trend,clear
from sc_copilot.gameplay import command

class MarketHistoryTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite')
        self.now=time.time()

    def quote(self,stamp,price=10,version='v1',terminal='A'):
        return {'commodity_name':'Gold','terminal_name':terminal,'game_version':version,'price_buy':price,'date_modified':stamp}

    def put(self,*rows):
        save_quotes(self.kb,'Gold',list(rows),now=self.now)

    def test_distinct_observations_and_patch_isolation(self):
        old=self.quote(self.now-600,10)
        latest=self.quote(self.now-300,15)
        self.put(old);self.put(old,latest,self.quote(self.now-60,100,'v2'))
        result=trend(self.kb,'Gold','v1','A','buy',1,now=self.now)
        self.assertIn('2 distinct usable',result)
        self.assertIn('+50.00%',result)
        self.assertIn('median 12.50',result)
        self.assertIn('2 distinct usable',command(self.kb,'/market-history Gold | v1 | A | buy | 1'))

    def test_conflict_and_invalid_times_excluded(self):
        stamp=self.now-300
        self.put(self.quote(stamp,10),self.quote(stamp,20),self.quote(self.now+100,50),self.quote(self.now-91*86400,50))
        result=trend(self.kb,'Gold','v1','A','buy',90,now=self.now)
        self.assertIn('0 distinct usable',result)
        self.assertIn('1 conflicting',result)

    def test_bounded_history_and_clear_preserve_current_cache(self):
        with patch('sc_copilot.market_history.MAX_ROWS',2):
            self.put(*(self.quote(self.now-i*60,10+i) for i in (4,3,2,1)))
        with self.kb.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM market_history').fetchone()[0],2)
        self.assertIn('current cache retained',clear(self.kb))
        with self.kb.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM market_history').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM market_cache').fetchone()[0],1)
