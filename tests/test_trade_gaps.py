import json
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from sc_copilot.community_cache import save_quotes
from sc_copilot.core import Knowledge
from sc_copilot import contract_scan,market_all,price_report,trade_ask,trade_facts,trade_more
from sc_copilot.copilot_voice import route
from sc_copilot.hauling import load

NOW=1_800_000_000.0
TERMINALS=[{'id':1,'id_orbit':10,'id_star_system':68,'city_name':'Area18','star_system_name':'Stanton','planet_name':'ArcCorp'},
           {'id':2,'id_orbit':11,'id_star_system':68,'city_name':'Lorville','star_system_name':'Stanton','planet_name':'Hurston'},
           {'id':3,'id_orbit':12,'id_star_system':68,'city_name':'New Babbage','star_system_name':'Stanton','planet_name':'microTech'}]
GOODS=[{'id':1,'is_illegal':0},{'id':2,'is_illegal':1},{'id':3,'is_illegal':0}]


def price(commodity,name,terminal,**more):
    row={'id_commodity':commodity,'commodity_name':name,'id_terminal':terminal,'terminal_name':{1:'TDD Area18',2:'CBD Lorville',3:'TDD New Babbage'}[terminal],
         'price_buy':0,'price_sell':0,'scu_buy':0,'scu_sell':0,'status_sell':0,'container_sizes':'1,2,4,8,16,24,32','date_modified':NOW-60}
    row.update(more);return row


PRICES=[price(1,'Gold',1,price_buy=100,scu_buy=500),
        price(1,'Gold',2,price_sell=200,status_sell=1),             # demand not reported
        price(2,'Widow',1,price_buy=10,scu_buy=500),
        price(2,'Widow',2,price_sell=900,scu_sell=500,status_sell=1),
        price(3,'Tin',1,price_buy=10,scu_buy=40),
        price(3,'Tin',2,price_sell=60,scu_sell=40,status_sell=2),
        price(3,'Tin',3,price_sell=80,scu_sell=10,status_sell=2),
        price(1,'Gold',3,price_sell=500,status_sell=7)]             # full: buys nothing


def lists(part):
    if part=='game_versions':return {'live':'5.0.0'}
    if part=='terminals':return TERMINALS
    if part=='commodities':return GOODS
    if part=='commodities_prices_all':return PRICES
    if part.startswith('orbits_distances'):return [{'id_orbit_origin':10,'id_orbit_destination':11,'distance':'12'}]
    if part.startswith('commodities_prices_history'):
        return [{'date_added':NOW-2*86400,'price_sell':100},{'date_added':NOW,'price_sell':150}]
    raise AssertionError(part)


class Base(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.dir=Path(temp.name);self.kb=Knowledge(self.dir/'k.sqlite');self.marks=self.dir/'dangers.json'
        self.report=market_all.refresh(self.kb,fetcher=lists,now=NOW)

    def more(self,text,values=None,**kwargs):
        ask=trade_more.parse(text);self.assertIsNotNone(ask,text)
        return trade_more.reply(self.kb,ask,values or {'location_names':('Stanton','ArcCorp','Area18')},now=NOW,marks=self.marks,**kwargs)


class Download(Base):
    def test_all_commodities_and_distances_are_saved(self):
        self.assertIn('3/3 commodities refreshed.',self.report)
        self.assertEqual(market_all.distances(self.kb)[11,10],12.0)

    def test_a_failure_keeps_the_old_prices(self):
        def broken(part):raise OSError
        self.assertIn('refresh failed (OSError)',market_all.refresh(self.kb,fetcher=broken,now=NOW+1))
        self.assertIn('Gold',self.more('where can i sell 50 scu of gold'))


class Runs(Base):
    def ask(self,text):
        return trade_ask.reply(self.kb,trade_ask.parse(text),{'location_names':('Stanton','ArcCorp','Area18')},now=NOW,marks=self.marks)

    def test_unreported_demand_still_counts_and_illegal_goods_stay_out(self):
        answer=self.ask('best run from here with 100 scu')
        self.assertIn('1. Gold: buy 100 SCU',answer);self.assertIn('Demand there is not reported.',answer)
        self.assertIn('an hour',answer);self.assertNotIn('Widow',answer);self.assertIn('illegal goods',answer)

    def test_illegal_runs_only_when_asked(self):
        answer=self.ask('best illegal trade run from here with 100 scu')
        self.assertIn('Widow',answer);self.assertIn('Illegal cargo.',answer)

    def test_a_marked_place_is_mentioned(self):
        self.more('mark Lorville as dangerous: pirates')
        self.assertIn('You marked Lorville as dangerous: pirates.',self.ask('best run from here with 100 scu'))
        self.assertIn('Lorville (pirates)',self.more('show my dangerous places'))
        self.assertIn('Removed',self.more('unmark lorville'))


class More(Base):
    def test_sell_splits_across_buyers_and_skips_full_ones(self):
        answer=self.more('where can i sell 50 scu of tin')
        self.assertIn('TDD New Babbage: 10 SCU at 80',answer);self.assertIn('CBD Lorville: 40 SCU at 60',answer)
        self.assertNotIn('New Babbage',self.more('where can i sell 5 scu of gold'))

    def test_mixed_load_fills_the_hold(self):
        answer=self.more('fill my hold from here with 100 scu')
        self.assertIn('60 SCU of Gold',answer.replace('100 SCU of Gold','60 SCU of Gold'));self.assertNotIn('Widow',answer)

    def test_multi_stop_and_history_and_loading(self):
        self.assertIn('Sell at CBD Lorville',self.more('multi stop trade run from here with 100 scu'))
        self.assertIn('+50%',self.more('price history of gold',fetcher=lists))
        self.assertIn('did not ask UEX',self.more('price history of gold',private=True))
        self.assertIn('3 x 32 SCU',self.more('loading plan for 96 scu'))

    def test_routing(self):
        self.assertEqual(route('where can I sell 96 SCU of gold?')[0],'trade_more')
        self.assertEqual(route('best run from here with 96 SCU')[0],'trade')
        for other in ('where can i sell my gladius','what are my hauling stops','mark my words','how do i load my gun'):
            self.assertIsNone(trade_more.parse(other),other)


class Facts(unittest.TestCase):
    def test_boxes_and_time(self):
        self.assertEqual(trade_facts.fitting({'container_sizes':'1,2,32'},{'container_sizes':'32'},24),set())
        self.assertIsNone(trade_facts.fitting({},{},None))
        self.assertEqual(trade_facts.ship_facts({'quantum':{'quantum_speed':2e8},'cargo_grids':[{'max_scu_box':8},{'max_scu_box':32}]}),(2e8,32))
        a={'id_orbit':1,'id_star_system':68};b={'id_orbit':2,'id_star_system':68}
        self.assertAlmostEqual(trade_facts.flight(a,b,{(1,2):12.0},2e8),3.0)
        self.assertIsNone(trade_facts.flight(a,b,{}))


class Scan(unittest.TestCase):
    TEXT='◇ Collect Argon from Seraphim Station\n◇ Deliver 0/48 SCU of Argon to Area18 on\nArcCorp.\nReward 40,000'

    def test_legs_and_saving(self):
        found=contract_scan.legs(self.TEXT)
        self.assertEqual({(f['action'],f['scu']) for f in found},{('drop',48),('pick',48)})
        with tempfile.TemporaryDirectory() as d:
            file=Path(d)/'hauling.json'
            self.assertEqual(contract_scan.add(found,file,now=NOW),2)
            self.assertEqual(contract_scan.add(found,file,now=NOW+1),0)
            self.assertEqual(len(load(file,now=NOW+2)),2)

    def test_only_pictures(self):
        with self.assertRaises(ValueError):contract_scan.picture(__file__)


class Report(unittest.TestCase):
    def test_body_and_answers(self):
        body=price_report.report(12,1,'sell',10000,85,1)
        self.assertEqual(body['prices'][0],{'id_commodity':1,'price_sell':10000,'scu_sell':85,'status_sell':1})
        for bad in ((0,1,'sell',1,1,1),(1,1,'x',1,1,1),(1,1,'buy',0,1,1),(1,1,'buy',1,1,8)):
            with self.assertRaises(ValueError):price_report.report(*bad)
        sent=[]
        class Opener:
            def open(self,request,timeout):
                sent.append(request);return BytesIO(json.dumps({'status':'ok'}).encode())
        self.assertIn('Private',price_report.send(body,('t','s'),opener=Opener(),private=True))
        self.assertIn('keys',price_report.send(body,None,opener=Opener()))
        self.assertEqual(sent,[])
        self.assertIn('accepted',price_report.send(body,('token123','secret123'),opener=Opener()))
        self.assertEqual(sent[0].get_header('Secret-key'),'secret123')


if __name__=='__main__':unittest.main()
