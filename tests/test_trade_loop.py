import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.community_cache import save_quotes
from sc_copilot.trade_loop import report,fill,hop,home,command as loop_command
from sc_copilot.trade_here import levels
from sc_copilot.gameplay import command

LORVILLE={'star_system_name':'Stanton','planet_name':'Hurston','city_name':'Lorville'}
EVERUS={'star_system_name':'Stanton','planet_name':'Hurston','orbit_name':'Hurston','space_station_name':'Everus Harbor'}
AREA18={'star_system_name':'Stanton','planet_name':'ArcCorp','city_name':'Area18'}
PYRO={'star_system_name':'Pyro','planet_name':'Pyro I','space_station_name':'Checkmate'}
HERE='Stanton > Hurston > Lorville'


class HopTests(unittest.TestCase):
    def test_jump_counts(self):
        t=lambda places,name='T':{'terminal_name':name,**places}
        self.assertEqual(hop(t(LORVILLE),t(LORVILLE,'U')),(0,True))
        self.assertEqual(hop(t(LORVILLE),t(EVERUS)),(0.5,True))
        self.assertEqual(hop(t(LORVILLE),t(AREA18)),(1,True))
        self.assertEqual(hop(t(LORVILLE),t(PYRO)),(3,True))
        self.assertEqual(hop(t({}),t(PYRO)),(1,False))
        names=levels(HERE)
        self.assertEqual(home(t(LORVILLE),names),(0,True))
        self.assertEqual(home(t(EVERUS),names),(0.5,True))
        self.assertEqual(home(t(AREA18),names),(1,True))
        self.assertEqual(home(t(PYRO),names),(3,True))
        self.assertEqual(home(t({},'Nowhere'),names),(1,False))


class ReportTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite');self.now=time.time()

    def put(self,name,rows,fetched=None):
        full=[{'commodity_name':name,'game_version':'4.5','date_modified':self.now-60,**r} for r in rows]
        save_quotes(self.kb,name,full,now=self.now-10 if fetched is None else fetched)

    def market(self):
        # Out: Gold Lorville -> Area18. Back: Tin Area18 -> Lorville. Far: Quartz Lorville -> Pyro (big but 6 jumps).
        self.put('Gold',[{'terminal_name':'TDD Lorville','price_buy':10,'scu_buy':100,**LORVILLE},
                         {'terminal_name':'TDD Area 18','price_sell':20,'scu_sell':100,**AREA18}])
        self.put('Tin',[{'terminal_name':'TDD Area 18','price_buy':1,'scu_buy':100,**AREA18},
                        {'terminal_name':'TDD Lorville','price_sell':5,'scu_sell':100,**LORVILLE}])
        self.put('Quartz',[{'terminal_name':'Admin Lorville','price_buy':1,'scu_buy':100,**LORVILLE},
                           {'terminal_name':'Checkmate','price_sell':60,'scu_sell':100,**PYRO}])

    def test_round_trip_ranked_first_and_far_needs_refuel(self):
        self.market()
        full=report(self.kb,'4.5',10,1000,0,60,100,10,HERE,now=self.now)
        # Quartz to Pyro: 590 net over 6 jumps (60% fuel) fits a full tank and earns more per jump.
        self.assertIn('1. About 590 aUEC for the loop, 6 jumps, about 60% QT fuel',full)
        self.assertNotIn('refuel first',full)
        low=report(self.kb,'4.5',10,1000,0,60,50,10,HERE,now=self.now)
        self.assertIn('Best loops on your current fuel:',low)
        first=low.split('\n1. ')[1].split('\n2. ')[0]
        self.assertIn('About 140 aUEC for the loop, 2 jumps, about 20% QT fuel',first)
        self.assertIn('Out: Gold, buy at TDD Lorville, sell at TDD Area 18; 10 SCU',first)
        self.assertIn('Back: Tin, buy at TDD Area 18, sell at TDD Lorville; 10 SCU, about 40 net',first)
        self.assertIn('Worth more, but refuel first:',low)
        self.assertLess(low.index('Gold'),low.index('Quartz'))
        empty=report(self.kb,'4.5',10,1000,0,60,25,10,HERE,now=self.now)
        self.assertIn('Nothing fits 5% usable quantum fuel. Refuel first for these:',empty)

    def test_empty_return_and_no_cache(self):
        self.assertIn('No cached market reports',report(self.kb,'4.5',10,1000,0,60,80,10,HERE,now=self.now))
        self.put('Gold',[{'terminal_name':'TDD Lorville','price_buy':10,'scu_buy':100,**LORVILLE},
                         {'terminal_name':'Admin Everus','price_sell':20,'scu_sell':100,**EVERUS}])
        text=report(self.kb,'4.5',10,1000,0,60,80,10,HERE,now=self.now)
        self.assertIn('About 100 aUEC for the loop, 1 jumps, about 10% QT fuel',text)
        self.assertIn('Back: fly home empty',text)
        self.assertIn('No profitable trips',report(self.kb,'4.5',10,1000,0,60,80,10,'Pyro > Pyro I > Checkmate',now=self.now))
        self.put('Old',[{'terminal_name':'TDD Lorville','price_buy':10,'scu_buy':100}],fetched=self.now-7200)
        self.assertIn('1 commodity caches older',report(self.kb,'4.5',10,1000,0,60,80,10,HERE,now=self.now))

    def test_invalid(self):
        for args in [('unknown',10,100,0,60,50,10,HERE),('4.5',0,100,0,60,50,10,HERE),('4.5',10,100,0,60,101,10,HERE),
                     ('4.5',10,100,0,60,50,0,HERE),('4.5',10,100,0,0,50,10,HERE),('4.5',10,100,0,60,50,10,'')]:
            with self.assertRaises(ValueError):report(self.kb,*args)

    def test_command(self):
        self.market()
        self.assertIn('Gold',command(self.kb,'/trade-loop 4.5 | 10 | 1000 | 0 | 60 | 100 | 10 | '+HERE))
        self.assertIn('Use /trade-loop',command(self.kb,'/trade-loop 4.5 | 10'))
        self.assertIn('No location yet',command(self.kb,'/trade-loop 4.5 | 10 | 1000 | 0 | 60 | 100 | 10'))
        self.assertIn('"ship" needs',command(self.kb,'/trade-loop 4.5 | ship | 1000 | 0 | 60 | 100 | 10 | Lorville'))
        self.assertIn('"live" needs',command(self.kb,'/trade-loop 4.5 | 10 | 1000 | 0 | 60 | live | 10 | Lorville'))
        self.assertIsNone(loop_command(self.kb,'/trade-here',[]))


class FillTests(unittest.TestCase):
    def test_fill_from_telemetry(self):
        live={'location_names':('Stanton','Hurston','Lorville'),'actor_uec_balance':52000,'quantum_fuel_pct':71.6}
        self.assertEqual(fill('/trade-loop 4.5 | ship | balance | 0 | 60 | live | 10',live,96),
                         '/trade-loop 4.5 | 96 | 52000 | 0 | 60 | 72 | 10 | Stanton > Hurston > Lorville')
        self.assertEqual(fill('/trade-loop 4.5 | ship | 900 | 0 | 60 | 50 | 10 | Area18',live),'/trade-loop 4.5 | ship | 900 | 0 | 60 | 50 | 10 | Area18')
        self.assertEqual(fill('/trade-loop 4.5 | 8 | balance | 0 | 60 | live | 10',{}),'/trade-loop 4.5 | 8 | balance | 0 | 60 | live | 10')
        self.assertEqual(fill('/trade-here 4.5 | 8 | balance | 0 | 60',live),'/trade-here 4.5 | 8 | balance | 0 | 60')
        self.assertEqual(fill('/trade-loop 4.5 | ship | 9 | 0 | 60 | live | 10 | X',{'quantum_fuel_pct':float('nan')},float('inf')),
                         '/trade-loop 4.5 | ship | 9 | 0 | 60 | live | 10 | X')


if __name__=='__main__':unittest.main()
