import json
import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.community_cache import save_quotes
from sc_copilot.copilot_voice import route,wake_command
from sc_copilot.trade_ask import parse,reply,ago

LORVILLE={'star_system_name':'Stanton','planet_name':'Hurston','city_name':'Lorville'}
EVERUS={'star_system_name':'Stanton','planet_name':'Hurston','orbit_name':'Hurston','space_station_name':'Everus Harbor'}
AREA18={'star_system_name':'Stanton','planet_name':'ArcCorp','city_name':'Area18'}
PYRO={'star_system_name':'Pyro','planet_name':'Pyro I','space_station_name':'Checkmate'}
LIVE={'location_names':('Stanton','Hurston','Lorville'),'actor_uec_balance':125000}


class ParseTests(unittest.TestCase):
    def test_trade_questions(self):
        self.assertEqual(parse('best run from here with 96 SCU'),{'scu':96.0,'budget':None,'place':None})
        self.assertEqual(parse('Nexus, what is the best trade route from Area 18 with 96 scu and 200k'),{'scu':96.0,'budget':200000.0,'place':'area 18'})
        self.assertEqual(parse('best cargo run with 1.5k scu, budget 500,000'),{'scu':1500.0,'budget':500000.0,'place':None})
        self.assertEqual(parse('give me a good trade run out of Port Olisar using 46 SCU')['place'],'port olisar')
        self.assertEqual(parse('where should I trade from Lorville?')['place'],'lorville')
        for text in ('what should I haul','find me a trade route','most profitable route from here','any good hauling loops'):
            with self.subTest(text=text):self.assertIsNotNone(parse(text))

    def test_not_trade_questions(self):
        for text in ('best ship for trade','what is the best cargo ship','run a pre-flight check','best mission run','best bounty route',
                     'best mining route','tell me about Lorville','how is my fuel','x'*300,'',None):
            with self.subTest(text=text):self.assertIsNone(parse(text))

    def test_bare_number_is_not_money_and_bad_sizes_refused(self):
        self.assertIsNone(parse('best run from here with 5000')['budget'])
        self.assertIsNone(parse('best run with 0 scu'))
        self.assertIsNone(parse('best run with 9000k scu'))

    def test_ago(self):
        self.assertEqual(ago(30),'just now');self.assertEqual(ago(600),'10 minutes ago')
        self.assertEqual(ago(3*3600),'3 hours ago');self.assertEqual(ago(3*86400),'3 days ago')


class VoiceRouteTests(unittest.TestCase):
    def test_route_and_wake(self):
        self.assertEqual(route('best run from here with 96 SCU',LIVE),('trade',{'scu':96.0,'budget':None,'place':None}))
        self.assertIsNotNone(wake_command('best run from here with 96 SCU'))
        self.assertIsNotNone(wake_command('best run from here with 96 SCU',('low confidence',)))   # read-only, so uncertain speech is fine
        self.assertNotEqual(route('run a pre-flight check'),('trade',None))


class ReplyTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.folder=Path(folder.name);self.kb=Knowledge(self.folder/'kb.sqlite');self.now=time.time()

    def put(self,name,rows,*,saved=600,reported=3*3600,version='4.5'):
        full=[{'commodity_name':name,'game_version':version,'date_modified':self.now-reported,**r} for r in rows]
        save_quotes(self.kb,name,full,now=self.now-saved)

    def stock(self):
        self.put('Gold',[{'terminal_name':'TDD Lorville','price_buy':10,'scu_buy':500,**LORVILLE},
                         {'terminal_name':'TDD Area 18','price_sell':20,'scu_sell':500,**AREA18}])
        self.put('Agricium',[{'terminal_name':'Admin Everus','price_buy':10,'scu_buy':500,**EVERUS},
                             {'terminal_name':'Checkmate','price_sell':400,'scu_sell':500,**PYRO}])
        self.put('Tin',[{'terminal_name':'TDD Area 18','price_buy':1,'scu_buy':500,**AREA18},
                        {'terminal_name':'TDD Lorville','price_sell':5,'scu_sell':500,**LORVILLE}])

    def test_spoken_answer_from_telemetry_location_says_price_age(self):
        self.stock()
        text=reply(self.kb,parse('best run from here with 96 SCU'),LIVE,spoken=True,now=self.now)
        self.assertTrue(text.startswith('Best run from Lorville with 96 SCU with your balance: Gold. Buy 96 SCU at TDD Lorville, sell at TDD Area 18, about 960 aUEC profit.'),text)
        self.assertIn('Prices reported 3 hours ago, saved 10 minutes ago.',text)
        self.assertIn('Next best: Agricium to Checkmate',text)   # same planet ranks after the buy right here
        self.assertNotIn('Tin',text)                             # buys elsewhere in the system come last

    def test_typed_answer_lists_tiers_jump_and_budget(self):
        self.stock()
        text=reply(self.kb,parse('best trade route from here with 96 scu and 500 auec'),LIVE,now=self.now)
        self.assertIn('Best run from Lorville with 96 SCU: from 3 saved UEX commodity price sets, game version 4.5',text)
        self.assertIn('1. Gold: buy 50 SCU at TDD Lorville (at your location), sell at TDD Area 18. About 500 aUEC profit; prices reported 3 hours ago',text)
        self.assertIn('sell at Checkmate, needs a jump to Pyro',text)
        self.assertIn('3. Tin',text);self.assertIn('Check prices, stock, legality',text)

    def test_typed_place_without_telemetry(self):
        self.stock()
        text=reply(self.kb,parse('best run from Area 18 with 96 SCU'),{},now=self.now)
        self.assertIn('Best run from Area 18 with 96 SCU (budget not limited',text);self.assertIn('1. Tin',text)

    def test_missing_location_cargo_and_prices(self):
        self.assertIn('do not know where you are',reply(self.kb,parse('best run with 96 SCU'),{},now=self.now))
        self.assertIn('How much cargo?',reply(self.kb,parse('best run from here'),LIVE,now=self.now))
        self.assertIn('no saved commodity prices',reply(self.kb,parse('best run from here with 96 SCU'),LIVE,now=self.now))

    def test_old_and_unprofitable_prices(self):
        self.put('Gold',[{'terminal_name':'TDD Lorville','price_buy':10,'scu_buy':500,**LORVILLE},
                         {'terminal_name':'TDD Area 18','price_sell':20,'scu_sell':500,**AREA18}],saved=3*86400)
        self.assertIn('the newest was saved 3 days ago',reply(self.kb,parse('best run from here with 96 SCU'),LIVE,now=self.now))
        self.put('Tin',[{'terminal_name':'TDD Lorville','price_buy':5,'scu_buy':500,**LORVILLE},
                        {'terminal_name':'TDD Area 18','price_sell':4,'scu_sell':500,**AREA18}])
        self.assertIn('nothing profitable in the 1 commodities',reply(self.kb,parse('best run from here with 96 SCU'),LIVE,now=self.now))

    def test_reports_older_than_two_days_are_left_out(self):
        self.put('Gold',[{'terminal_name':'TDD Lorville','price_buy':10,'scu_buy':500,**LORVILLE},
                         {'terminal_name':'TDD Area 18','price_sell':20,'scu_sell':500,**AREA18}],reported=3*86400)
        self.assertIn('nothing profitable',reply(self.kb,parse('best run from here with 96 SCU'),LIVE,now=self.now))

    def test_newest_game_version_is_used(self):
        self.put('Gold',[{'terminal_name':'TDD Lorville','price_buy':10,'scu_buy':500,**LORVILLE},
                         {'terminal_name':'TDD Area 18','price_sell':20,'scu_sell':500,**AREA18}],version='4.10')
        self.put('Tin',[{'terminal_name':'TDD Lorville','price_buy':1,'scu_buy':500,**LORVILLE},
                        {'terminal_name':'TDD Area 18','price_sell':50,'scu_sell':500,**AREA18}],version='4.9')
        text=reply(self.kb,parse('best run from here with 96 SCU'),LIVE,now=self.now)
        self.assertIn('game version 4.10',text);self.assertIn('Gold',text);self.assertNotIn('Tin',text)

    def test_cargo_from_ship_telemetry(self):
        data=self.folder/'data.json'
        data.write_text(json.dumps({'ships':[{'name':'Cutlass Black','class_name':'DRAK_Cutlass_Black','cargo_capacity':46,'version':'test'}]}))
        self.kb.ingest(data);self.stock()
        text=reply(self.kb,parse('best run from here'),{**LIVE,'ship_class':'DRAK_Cutlass_Black'},spoken=True,now=self.now)
        self.assertIn('with 46 SCU (your ship holds 46 SCU)',text);self.assertIn('Buy 46 SCU at TDD Lorville',text)


if __name__=='__main__':unittest.main()
