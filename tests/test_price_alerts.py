import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.community_cache import save_quotes
from sc_copilot.price_alerts import validate,scan,admit

class PriceAlertTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite')
        self.now=time.time()

    def put(self,name,terminal,version,observations):
        rows=[{'commodity_name':name,'terminal_name':terminal,'game_version':version,'date_modified':self.now-age,'price_buy':buy,'price_sell':sell} for age,buy,sell in observations]
        save_quotes(self.kb,name,rows,now=self.now)

    def test_scan_is_patch_age_side_and_terminal_specific(self):
        self.put('Gold','A','v1',[(600,100,100),(300,120,80)])
        self.put('Silver','B','v1',[(600,100,100),(300,102,102)])
        self.put('Stale','C','v1',[(7200,100,100),(300,200,200)])
        self.put('Other','D','v2',[(600,100,100),(300,200,200)])
        self.put('Conflict','E','v1',[(600,100,100),(300,200,200),(300,300,300)])
        rows=scan(self.kb,('v1',10,60),now=self.now)
        self.assertEqual(len(rows),2)
        self.assertEqual({(r[1],r[2],r[3]) for r in rows},{('Gold','A','buy'),('Gold','A','sell')})
        self.assertAlmostEqual(next(r[-1] for r in rows if r[3]=='buy'),20)
        self.assertAlmostEqual(next(r[-1] for r in rows if r[3]=='sell'),-20)

    def test_dedup_and_expiry(self):
        self.put('Gold','A','v1',[(600,100,100),(300,120,80)])
        rows=scan(self.kb,('v1',10,60),now=self.now)
        notices,seen=admit(rows,set(),self.now,60)
        self.assertEqual(len(notices),2)
        notices,seen=admit(rows,seen,self.now+1,60)
        self.assertFalse(notices)
        notices,seen=admit(rows,seen,self.now+3601,60)
        self.assertFalse(notices)
        self.assertFalse(seen)

    def test_empty_history_and_validation(self):
        self.assertEqual(scan(self.kb,('v1',10,60),now=self.now),[])
        for config in [('unknown',10,60),('v1',0,60),('v1',10,0),('v1',True,60)]:
            with self.assertRaises(ValueError):validate(*config)
