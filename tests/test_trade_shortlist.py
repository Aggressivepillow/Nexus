import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.community_cache import save_quotes
from sc_copilot.trade_shortlist import shortlist
from sc_copilot.gameplay import command

class TradeShortlistTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite')
        self.now=time.time()

    def put(self,name,buy,sell,stamp=None,patch='v1',fetched=None):
        t=self.now-60 if stamp is None else stamp
        rows=[{'commodity_name':name,'terminal_name':'A','game_version':patch,'price_buy':buy,'scu_buy':100,'date_modified':t},
              {'commodity_name':name,'terminal_name':'B','game_version':patch,'price_sell':sell,'scu_sell':100,'date_modified':t}]
        save_quotes(self.kb,name,rows,now=self.now-10 if fetched is None else fetched)

    def test_ranking_and_freshness(self):
        self.put('Gold',10,20)
        self.put('Laranite',10,30)
        self.put('Old',10,1000,stamp=self.now-7200)
        self.put('Wrong patch',10,1000,patch='v2')
        self.put('Expired',10,1000,fetched=self.now-7200)
        self.put('Future',10,1000,stamp=self.now+60)
        result=shortlist(self.kb,'v1',10,1000,5,60,now=self.now)
        self.assertIn('Laranite: A → B, 10 SCU; estimated net 195.00',result)
        self.assertIn('Gold: A → B, 10 SCU; estimated net 95.00',result)
        self.assertLess(result.index('Laranite:'),result.index('Gold:'))
        for name in ('Old','Wrong patch','Expired','Future'):
            self.assertNotIn(name+': A',result)
        self.assertIn('Laranite:',command(self.kb,'/cached-trade-shortlist v1 | 10 | 1000 | 5 | 60'))

    def test_invalid_limits_and_empty_cache(self):
        self.assertIn('No cached',shortlist(self.kb,'v1',10,100,0,60))
        for args in [('unknown',10,100,0,60),('v1',0,100,0,60),('v1',10,100,101,60),('v1',10,100,0,1441)]:
            with self.assertRaises(ValueError):shortlist(self.kb,*args)
