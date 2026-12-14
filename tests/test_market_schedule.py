import json
import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.community_cache import save_quotes
from sc_copilot.market_schedule import selection,refresh


def quote(name,price=10,patch='v1'):
    return {'commodity_name':name,'terminal_name':'Example','game_version':patch,'price_buy':price,'price_sell':20,'scu_buy':100,'scu_sell':100,'date_modified':time.time()-100}


class MarketScheduleTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite')

    def test_selection(self):
        self.assertEqual(selection(' Gold, Laranite '),('Gold','Laranite'))
        for text in ('','Gold, gold','Gold,','a,b,c,d,e,f,g,h,i'):
            with self.assertRaises(ValueError):selection(text)

    def test_independent_failure_retains_prior_cache(self):
        save_quotes(self.kb,'Gold',[quote('Gold')],now=time.time()-100)
        def fetch(name):
            if name=='Gold':raise OSError('fixture')
            return [quote(name,15)]
        self.assertIn('1/2 commodities refreshed',refresh(self.kb,'Gold,Laranite',fetcher=fetch,pause=0))
        with self.kb.connect() as db:
            result={name:json.loads(body) for name,body in db.execute('SELECT commodity,body FROM market_cache')}
        self.assertEqual(result['Gold'][0]['price_buy'],10)
        self.assertEqual(result['Laranite'][0]['price_buy'],15)

    def test_reject_older_write_and_unknown_patch(self):
        now=time.time()
        save_quotes(self.kb,'Gold',[quote('Gold',10)],now=now)
        for rows,stamp in (([quote('Gold',20)],now-1),([quote('Gold',20,'unknown')],now+1)):
            with self.assertRaises(ValueError):save_quotes(self.kb,'Gold',rows,now=stamp)
        with self.kb.connect() as db:
            self.assertEqual(json.loads(db.execute('SELECT body FROM market_cache').fetchone()[0])[0]['price_buy'],10)
