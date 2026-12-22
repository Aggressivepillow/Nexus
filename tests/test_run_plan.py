import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.community_cache import save_quotes
from sc_copilot.core import Knowledge
from sc_copilot.fuel_routes import tables
from sc_copilot.gameplay import command
from sc_copilot.run_plan import CONTRACTS,Job,Leg,build,parse_contracts,search
from sc_copilot.session_log import Session
from sc_copilot.work_ask import parse,reply
from test_refuel_ask import loc

LIVE={'location_names':('Stanton','Hurston','Lorville'),'actor_uec_balance':1000000,'ship_class':'TEST_Hauler','quantum_fuel_pct':80.0}
LORVILLE={'star_system_name':'Stanton','planet_name':'Hurston','city_name':'Lorville'}
AREA18={'star_system_name':'Stanton','planet_name':'ArcCorp','city_name':'Area18'}


def legs(*rows):
    return {pair:leg for a,b,m,f in rows for pair,leg in (((a,b),Leg(m,f)),((b,a),Leg(m,f)))}


class SearchTests(unittest.TestCase):
    TRADE=Job('gold','trade','gold','a','b',1000,5,scu=10)

    def run_search(self,jobs,links,fuel=100,limit=60,stops=None,cargo=10,tank=100,reserve=20):
        return search('a',fuel,tank,reserve,limit,cargo,links,stops or {},jobs)

    def kinds(self,result):return [s[0] for s in result.steps]

    def test_refuel_only_when_needed_and_counted_in_the_time(self):
        links=legs(('a','b',10,30),('a','s',2,5),('s','b',9,30))
        self.assertEqual(self.kinds(self.run_search([self.TRADE],links)[0]),['load','fly','drop'])
        best=self.run_search([self.TRADE],links,fuel=45,stops={'s':5})[0]
        self.assertIn('refuel',self.kinds(best));self.assertEqual((best.minutes,best.fuel),(5+2+5+9+5,70))
        self.assertEqual(self.run_search([self.TRADE],links,fuel=45)[0].jobs,[])                          # no stop: reserve kept
        self.assertEqual(self.run_search([self.TRADE],links,fuel=45,stops={'s':5},limit=25)[0].jobs,[])   # refuel no longer fits

    def test_cargo_is_shared_and_one_trade_at_a_time(self):
        haul=Job('haul','contract','haul','a','b',900,5,scu=6);links=legs(('a','b',10,5))
        both=self.run_search([self.TRADE,haul],links,limit=30)[0]
        self.assertEqual(both.net,1000)                                  # 16 SCU does not fit together, no time for two trips
        self.assertEqual(self.run_search([self.TRADE,haul],links,limit=30,cargo=16)[0].net,1900)
        other=Job('tin','trade','tin','a','b',800,5,scu=1)
        self.assertEqual(self.run_search([self.TRADE,other],links,limit=30,cargo=99)[0].net,1000)   # one budget, one trade cargo
        self.assertEqual(self.run_search([self.TRADE,Job('small gold','trade','gold','a','b',500,5,scu=1)],links,limit=500)[0].net,1000)

    def test_deadline_and_comparison(self):
        early=Job('bounty','contract','bounty',None,'b',500,10,deadline=20);links=legs(('a','b',10,5))
        best,contracts,trades,frontier=self.run_search([self.TRADE,early],links)
        self.assertEqual((best.net,contracts.net,trades.net),(1500,500,1000))
        self.assertLessEqual(next(s[4] for s in best.steps if s[0]=='work'),20)
        self.assertEqual([f.net for f in frontier],sorted(f.net for f in frontier));self.assertEqual(frontier[0].net,0)
        late=Job('bounty','contract','bounty',None,'b',500,10,deadline=19)
        self.assertEqual(self.run_search([late],links)[0].jobs,[])


class ParseTests(unittest.TestCase):
    def test_contracts(self):
        a,b=parse_contracts('Box run @ Lorville > Area18, 45000, 10, 16, 60; Bounty @ Everus Harbor, 30000, 20')
        self.assertEqual((a['name'],a['pickup'],a['place'],a['pay'],a['work'],a['scu'],a['deadline']),('Box run','Lorville','Area18',45000,10,16,60))
        self.assertEqual((b['pickup'],b['place'],b['scu'],b['deadline']),(None,'Everus Harbor',0,float('inf')))
        self.assertEqual(parse_contracts('none'),[])
        for bad in ('Bounty, 5, 5','Bounty @ A, 5','B @ A > C > D, 5, 5','B @ A, 5, 5, 9','B @ A, x, 5','B @ A, 5, 5; b @ C, 5, 5','B @ A, -1, 5','B @ , 5, 5',
                    '; '.join(f'B{i} @ A, 5, 5' for i in range(CONTRACTS+1))):
            with self.subTest(bad=bad),self.assertRaises(ValueError):parse_contracts(bad)

    def test_plan_questions(self):
        for text,minutes,scu,jobs in (('plan my next 90 minutes',90,None,True),('plan a trade run with refuel stops with 96 SCU',None,96,False),
                                 ('plan my missions and trade runs for the next 2 hours',120,None,True),('Nexus, plan some hauling between contracts',None,None,True)):
            with self.subTest(text=text):self.assertEqual(parse(text),{'minutes':minutes,'trade':True,'plan':True,'scu':scu,'contracts':jobs})
        for text in ('plan my route','plan a trade run from here with 96 SCU','should I plan ahead'):
            with self.subTest(text=text):self.assertIsNone(parse(text))


class PlanTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.folder=Path(folder.name);self.kb=Knowledge(self.folder/'kb.sqlite');self.now=time.time()
        body={'ships':[{'name':'Hauler','class_name':'TEST_Hauler','cargo_capacity':100,'version':'4.5'}],
              'locations':[loc('Hurston','Stanton','Stanton',kind='Planet'),loc('ArcCorp','Stanton','Stanton',kind='Planet'),loc('Lorville','Stanton','Hurston'),loc('Area18','Stanton','ArcCorp'),
                           loc('Everus Harbor','Stanton','Hurston',description='Refuel and repair your ship here.'),loc('Baijini Point','Stanton','ArcCorp',description='Come here to refuel.')]}
        path=self.folder/'s.json';path.write_text(json.dumps(body));self.kb.ingest(path);self.stock()
        self.log=[Session(started=1.0,ended=2.0,played=3600.0,contracts=[{'title':'Bounty','payout':30000,'seconds':1800}]*3)]

    def stock(self,saved=600):
        rows=[{'terminal_name':'L19 Lorville','price_buy':100,'price_sell':0,'scu_buy':500,**LORVILLE},{'terminal_name':'TDD Area18','price_buy':0,'price_sell':500,'scu_sell':500,**AREA18}]
        save_quotes(self.kb,'Gold',[{'commodity_name':'Gold','game_version':'4.5','date_modified':self.now-7200,**r} for r in rows],now=self.now-saved)

    def plan(self,contracts='none',minutes=60,fuel='80',extra=''):
        return command(self.kb,f'/run-plan {minutes} | Lorville | 100 | 1000000 | {fuel} | {contracts}{extra}')

    def ask(self,question='plan my next hour',values=LIVE,log=None,**kw):
        return reply(self.kb,parse(question),values,self.log if log is None else log,now=self.now,**kw)

    def test_joint_plan(self):
        text=self.plan('Boxes @ Lorville > Area18, 25000, 5, 20',minutes=30)
        self.assertIn('about 57,000 aUEC in 28 minutes, ending with 70% quantum fuel',text)     # 80 SCU of gold beside the 20 SCU contract
        self.assertIn('Buy 80 SCU of Gold at L19 Lorville (reported 2 hours ago)',text);self.assertIn('Deliver Boxes at Area18, 25,000 aUEC',text)
        self.assertIn('Together this beats contracts alone (25,000 aUEC) and trading alone (40,000 aUEC)',text)
        self.assertIn('time and fuel guessed',text);self.assertIn('Guessed legs count 8 min and 10% fuel per jump',text)

    def test_low_fuel_adds_a_listed_refuel_stop(self):
        text=self.plan(fuel='25')
        self.assertIn('Refuel at Everus Harbor',text);self.assertIn('Sell 100 SCU of Gold at TDD Area18',text)
        self.assertIn('Nothing fits',self.plan(fuel='20'))

    def test_saved_legs_replace_guesses(self):
        with self.kb.connect() as db:
            tables(db);db.execute("INSERT INTO fuel_edges VALUES ('Lorville','Area18',12,33)")
        text=self.plan()
        self.assertIn('in 22 minutes, ending with 47%',text);self.assertNotIn('guessed',text.casefold())
        self.assertIn('ending with 94 units',self.plan(fuel='127/200'))

    def test_saved_waypoint_reaches_a_place_without_a_record(self):
        with self.kb.connect() as db:
            tables(db);db.executemany('INSERT INTO fuel_edges VALUES (?,?,?,?)',[('Lorville','My Cave Marker',5,5),('My Cave Marker','Hideout',5,5)])
        self.assertIn('Fly from My Cave Marker to Hideout, 5 min.',self.plan('Rescue @ Hideout, 90000, 10',minutes=20))

    def test_unknown_place_is_said(self):
        self.assertIn('no location record for Nowhereville, so I counted one jump',self.plan('Rescue @ Nowhereville, 90000, 10'))

    def test_command_errors(self):
        self.assertIn('Use /run-plan',command(self.kb,'/run-plan 60 | Lorville'))
        self.assertIn('Advisor input',self.plan(fuel='120'));self.assertIn('Left out',self.plan('Far @ Area18, 10, 55'))
        self.assertIn('more cargo space',self.plan('Big @ Lorville > Area18, 10, 5, 500'))

    def test_session_plan_from_history_and_prices(self):
        text=self.ask()
        self.assertIn('Plan for 1 hour: about 70,000 aUEC in 48 minutes.',text);self.assertIn('Sell 100 SCU of Gold',text)
        self.assertIn('Then do Bounty once, about 30 minutes and 30,000 aUEC each time',text);self.assertIn('rough guesses',text)
        spoken=self.ask(spoken=True)
        self.assertNotIn('\n',spoken);self.assertIn('Buy 100 SCU of Gold at L19 Lorville, then sell it at TDD Area18. That leaves about 70 percent',spoken)
        self.assertIn('Plan for 2 hours',self.ask('plan my evening'));text=self.ask('plan a cargo run with a refuel stop with 10 SCU');self.assertIn('10 SCU of Gold',text);self.assertNotIn('Bounty',text)

    def test_learned_time_is_used(self):
        text=self.ask(trips={('Lorville','Area18'):[1200]*3},log=[])
        self.assertIn('Fly from Lorville to Area18, 20 min (fuel guessed)',text);self.assertIn('in 30 minutes',text)

    def test_session_without_live_data(self):
        text=self.ask(values={})
        self.assertIn('Do Bounty 2 times',text);self.assertNotIn('Gold',text)
        self.assertIn('no paid contracts',self.ask(values={},log=[]))
        self.assertIn('planned with a full tank',self.ask(values={k:v for k,v in LIVE.items() if k!='quantum_fuel_pct'}))
        self.now+=3*86400;self.assertNotIn('Gold',self.ask())

    def test_full_size_plan(self):
        places=['Lorville','Area18','Everus Harbor','Baijini Point']
        for i in range(6):
            rows=[{'terminal_name':'L19 Lorville','price_buy':100+i,'scu_buy':500,**LORVILLE},{'terminal_name':'TDD Area18','price_sell':500,'scu_sell':500,**AREA18}]
            save_quotes(self.kb,f'Metal{i}',[{'commodity_name':f'Metal{i}','game_version':'4.5','date_modified':self.now-60,**r} for r in rows],now=self.now-60)
        contracts=[{'name':f'C{i}','pickup':places[i],'place':places[(i+1)%4],'pay':10000.0+i,'work':5,'scu':10,'deadline':float('inf')} for i in range(4)]
        _,(best,*_),_,_=build(self.kb,'Lorville',contracts,720,100,1e6,40,now=self.now)
        self.assertEqual(len([j for j in best.jobs if j.kind=='contract']),4);self.assertGreaterEqual(len([j for j in best.jobs if j.kind=='trade']),1)

        # Too many combinations: fewer trades are weighed, and it says so.
        with patch('sc_copilot.run_plan.MAX_STATES',400):_,(best,*_),notes,_=build(self.kb,'Lorville',contracts[:1],120,100,1e6,40,now=self.now)
        self.assertTrue(best.jobs);self.assertTrue(any('To keep planning quick' in n for n in notes),notes)


if __name__=='__main__':unittest.main()
