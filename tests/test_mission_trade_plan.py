import json
import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.community_cache import save_quotes
from sc_copilot.fuel_routes import tables
from sc_copilot.gameplay import command
from sc_copilot.mission_trade_plan import compare

class MissionTradeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.kb=Knowledge(Path(tmp.name)/'db.sqlite');self.now=time.time()
        with self.kb.connect() as db:
            tables(db)
            db.executemany('INSERT INTO fuel_edges VALUES (?,?,?,?)',[('A','B',10,3),('B','A',10,3)])
        self.spec=dict(patch='v1',origin='A',destination='B',mission='Delivery',confirmed=True,
                       reward=1000,mission_cost=100,operating_cost=100,budget=1000,cargo=10,
                       capacity=10,fuel=10,reserve=2,mission_minutes=10,mission_fuel=1,
                       mission_deadline=40,return_deadline=60,commodity='Gold',buy_terminal='Terminal A',
                       sell_terminal='Terminal B',trade_fee=5,load_minutes=5,unload_minutes=5,quote_age=60)
        self.quotes()
    def quotes(self,age=60,conflict=False):
        rows=[dict(commodity_name='Gold',terminal_name='Terminal A',game_version='v1',price_buy=10,scu_buy=100,date_modified=self.now-age),
              dict(commodity_name='Gold',terminal_name='Terminal B',game_version='v1',price_sell=20,scu_sell=100,date_modified=self.now-age)]
        if conflict:rows.append({**rows[0],'terminal_name':'terminal a','price_buy':1})
        save_quotes(self.kb,'Gold',rows,now=self.now-10)
    def run_case(self,**changes):
        return compare(self.kb,{**self.spec,**changes},now=self.now)
    def test_round_trip_and_hourly_comparison(self):
        result=self.run_case()
        self.assertIn('Mission only: 30 min, return fuel 3 ticks, net 800.00 aUEC; 1,600.00 aUEC/hour',result)
        self.assertIn('Combined total: 40 min, return fuel 3 ticks, net 895.00 aUEC; 1,342.50 aUEC/hour',result)
        self.assertIn('Higher estimated hourly earnings: mission only',result)
        self.assertIn('Combined:',command(self.kb,'/mission-trade-plan '+json.dumps(self.spec)))
    def test_upfront_budget_reservation(self):
        result=self.run_case(budget=255)
        self.assertIn('5 SCU',result)
        self.assertIn('net 845.00 aUEC',result)
        self.assertIn('Budget insufficient',self.run_case(budget=199))
    def test_deadlines_and_fuel(self):
        result=self.run_case(mission_deadline=24)
        self.assertIn('Mission only:',result)
        self.assertIn('Combined round trip infeasible',result)
        self.assertIn('Mission-only round trip infeasible',self.run_case(fuel=8))
        self.assertIn('Mission not confirmed',self.run_case(confirmed=False))
    def test_stale_and_conflicting_quotes(self):
        self.quotes(age=7200)
        self.assertIn('no unique profitable fresh quote pair',self.run_case())
        self.quotes(conflict=True)
        result=self.run_case()
        self.assertIn('1 conflicting terminal groups',result)
        self.assertNotIn('Combined total:',result)
    def test_wrong_patch_and_invalid_schema(self):
        self.assertIn('no unique profitable fresh quote pair',self.run_case(patch='v2'))
        with self.assertRaises(ValueError):self.run_case(cargo=True)
        with self.assertRaises(ValueError):self.run_case(extra='unexpected')
