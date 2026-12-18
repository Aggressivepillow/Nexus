import json
import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.community_cache import save_quotes
from sc_copilot.trade_here import report,closeness,levels,fill
from sc_copilot.gameplay import command

LORVILLE={'star_system_name':'Stanton','planet_name':'Hurston','city_name':'Lorville'}
EVERUS={'star_system_name':'Stanton','planet_name':'Hurston','orbit_name':'Hurston','space_station_name':'Everus Harbor'}
ARIAL={'star_system_name':'Stanton','planet_name':'Hurston','moon_name':'Arial','outpost_name':'HDMS-Bezdek'}
AREA18={'star_system_name':'Stanton','planet_name':'ArcCorp','city_name':'Area18'}
PYRO={'star_system_name':'Pyro','planet_name':'Pyro I','space_station_name':'Checkmate'}
HERE='Stanton > Hurston > Lorville'


class ClosenessTests(unittest.TestCase):
    def test_tiers(self):
        row=lambda places,terminal='Admin':{'terminal_name':terminal,**places}
        names=levels(HERE)
        self.assertEqual(closeness(row(LORVILLE),names),0)
        self.assertEqual(closeness(row({},'TDD - Lorville'),names),0)        # Terminal name only, as in older caches.
        self.assertEqual(closeness(row(EVERUS),names),1)
        self.assertEqual(closeness(row(ARIAL),names),1)
        self.assertEqual(closeness(row(AREA18),names),2)
        self.assertIsNone(closeness(row(PYRO),names))
        self.assertEqual(closeness(row(AREA18,'TDD - Area 18'),levels('Area18')),0)   # Spacing and case ignored.
        self.assertIsNone(closeness(row(LORVILLE),levels('Stanton')))
        self.assertIsNone(closeness(row({},'Lor'),levels('Lor')))                     # Too short for a name-in-terminal match.

    def test_levels_validated(self):
        for bad in ('',' > ','a>'*9+'a','x\x01y'):
            with self.assertRaises(ValueError):levels(bad)


class ReportTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite');self.now=time.time()

    def put(self,name,rows,fetched=None):
        t=self.now-60
        full=[{'commodity_name':name,'game_version':'4.5','date_modified':t,**r} for r in rows]
        save_quotes(self.kb,name,full,now=self.now-10 if fetched is None else fetched)

    def test_tiers_order_and_jump_note(self):
        self.put('Gold',[{'terminal_name':'TDD Lorville','price_buy':10,'scu_buy':100,**LORVILLE},
                         {'terminal_name':'TDD Area 18','price_sell':20,'scu_sell':100,**AREA18}])
        self.put('Agricium',[{'terminal_name':'Admin Everus','price_buy':10,'scu_buy':100,**EVERUS},
                             {'terminal_name':'Checkmate','price_sell':40,'scu_sell':100,**PYRO}])
        self.put('Tin',[{'terminal_name':'TDD Area 18','price_buy':1,'scu_buy':100,**AREA18},
                        {'terminal_name':'TDD Lorville','price_sell':5,'scu_sell':100,**LORVILLE}])
        self.put('Quartz',[{'terminal_name':'Checkmate','price_buy':1,'scu_buy':100,**PYRO},
                           {'terminal_name':'TDD Lorville','price_sell':500,'scu_sell':100,**LORVILLE}])
        text=report(self.kb,'4.5',10,1000,0,60,HERE,now=self.now)
        self.assertIn('- Gold: buy at TDD Lorville, sell at TDD Area 18; 10 SCU, about 100 aUEC net',text)
        self.assertIn('- Agricium: buy at Admin Everus, sell at Checkmate (in Pyro: jump needed)',text)
        self.assertIn('- Tin: buy at TDD Area 18',text)
        self.assertNotIn('Quartz',text)   # Buying in another system is not "from here".
        self.assertLess(text.index('At your location:'),text.index('Same planet or moon:'))
        self.assertLess(text.index('Same planet or moon:'),text.index('Same system:'))
        self.assertIn('Gold',command(self.kb,'/trade-here 4.5 | 10 | 1000 | 0 | 60 | '+HERE))

    def test_old_cache_without_places_and_empty(self):
        self.assertIn('No cached market reports',report(self.kb,'4.5',10,1000,0,60,HERE,now=self.now))
        self.put('Gold',[{'terminal_name':'TDD Lorville','price_buy':10,'scu_buy':100},{'terminal_name':'Far','price_sell':20,'scu_sell':100}])
        text=report(self.kb,'4.5',10,1000,0,60,HERE,now=self.now)
        self.assertIn('no UEX location names',text);self.assertIn('Gold',text)
        text=report(self.kb,'4.5',10,1000,0,60,'Stanton > microTech > New Babbage',now=self.now)
        self.assertIn('No profitable buys',text)
        self.put('Old',[{'terminal_name':'TDD Lorville','price_buy':10,'scu_buy':100}],fetched=self.now-7200)
        self.assertIn('1 commodity caches older',report(self.kb,'4.5',10,1000,0,60,HERE,now=self.now))

    def test_cache_keeps_clean_place_names_only(self):
        self.put('Gold',[{'terminal_name':'A','price_buy':10,'scu_buy':100,'planet_name':'Hurston','city_name':'bad\x00name','moon_name':5}])
        with self.kb.connect() as db:row=json.loads(db.execute('SELECT body FROM market_cache').fetchone()[0])[0]
        self.assertEqual(row['planet_name'],'Hurston');self.assertNotIn('city_name',row);self.assertNotIn('moon_name',row)

    def test_invalid(self):
        for args in [('unknown',10,100,0,60,HERE),('4.5',0,100,0,60,HERE),('4.5',10,100,101,60,HERE),('4.5',10,100,0,0,HERE),('4.5',10,100,0,60,'')]:
            with self.assertRaises(ValueError):report(self.kb,*args)
        self.assertIn('Use /trade-here',command(self.kb,'/trade-here 4.5 | 10'))


class FillTests(unittest.TestCase):
    def test_fill_from_telemetry(self):
        live={'location_names':('Stanton','Hurston','Lorville'),'actor_uec_balance':52000}
        self.assertEqual(fill('/trade-here 4.5 | 100 | balance | 0 | 60',live),'/trade-here 4.5 | 100 | 52000 | 0 | 60 | Stanton > Hurston > Lorville')
        self.assertEqual(fill('/trade-here 4.5 | 100 | 900 | 0 | 60 | Area18',live),'/trade-here 4.5 | 100 | 900 | 0 | 60 | Area18')
        self.assertEqual(fill('/trade-here 4.5 | 100 | balance | 0 | 60',{}),'/trade-here 4.5 | 100 | balance | 0 | 60')
        self.assertEqual(fill('/cached-spread x',live),'/cached-spread x')

    def test_unfilled_command_explains(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        kb=Knowledge(Path(folder.name)/'kb.sqlite')
        self.assertIn('No location yet',command(kb,'/trade-here 4.5 | 100 | 900 | 0 | 60'))
        self.assertIn('needs official telemetry',command(kb,'/trade-here 4.5 | 100 | balance | 0 | 60 | Lorville'))


if __name__=='__main__':unittest.main()
