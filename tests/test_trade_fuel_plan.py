import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.community_cache import save_quotes
from sc_copilot.fuel_routes import tables
from sc_copilot.trade_fuel_plan import plan,mapping
from sc_copilot.gameplay import command

class TradeFuelTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.kb=Knowledge(Path(tmp.name)/'kb.sqlite');self.now=time.time()
        with self.kb.connect() as db:
            tables(db)
            db.executemany('INSERT INTO fuel_edges VALUES (?,?,?,?)',[('A','B',10,4),('B','C',10,4)])
        for name,buy,sell,price,stamp in [('Gold','A','B',20,self.now-60),('Unreachable','C','A',100,self.now-60),('Unmapped','X','Y',100,self.now-60),('Stale','A','B',100,self.now-7200)]:
            save_quotes(self.kb,name,[{'commodity_name':name,'terminal_name':buy,'game_version':'v1','price_buy':10,'scu_buy':100,'date_modified':stamp},{'commodity_name':name,'terminal_name':sell,'game_version':'v1','price_sell':price,'scu_sell':100,'date_modified':stamp}],now=self.now-10)
    def run_plan(self,initial=10,aliases=None):
        return plan(self.kb,'v1',10,1000,5,60,10,initial,2,5,aliases,now=self.now)
    def test_feasible_and_unreachable(self):
        result=self.run_plan()
        self.assertIn('Gold: A → B',result)
        self.assertIn('380.00 aUEC/hour',result)
        self.assertIn('1 feasible; 1 unmapped or same-location; 1 no feasible route',result)
        self.assertNotIn('Stale:',result)
        self.assertNotIn('Unreachable:',result)
        self.assertIn('Starts at buy terminal',result)
    def test_fuel_reserve_and_explicit_mapping(self):
        self.assertIn('No feasible candidate',self.run_plan(initial=3))
        result=self.run_plan(aliases={'X':'A','Y':'B'})
        self.assertIn('Unmapped: X → Y',result)
        self.assertIn('2 feasible',result)
        with self.assertRaises(ValueError):self.run_plan(aliases={'X':'unknown'})
    def test_command_and_mapping_validation(self):
        self.assertIn('Gold:',command(self.kb,'/cached-trade-fuel-plan v1 | 10 | 1000 | 5 | 60 | 10 | 10 | 2 | 5'))
        for raw in ('[]','{"A":1}','{"A":"B","A":"C"}'):
            with self.assertRaises(ValueError):mapping(raw)
    def test_empty_network_read_only(self):
        with self.kb.connect() as db:
            db.execute('DROP TABLE fuel_edges')
            db.execute('DROP TABLE refuel_stops')
        self.assertIn('No feasible candidate',self.run_plan())
        with self.kb.connect() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='fuel_edges'").fetchone())
