import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.activity_history import record
from sc_copilot.community_cache import save_quotes
from sc_copilot.copilot_voice import route,wake_command
from sc_copilot.core import Knowledge
from sc_copilot.session_log import Session,Tracker,load,save
from sc_copilot.work_ask import contracts,parse,reply

LORVILLE={'star_system_name':'Stanton','planet_name':'Hurston','city_name':'Lorville'}
AREA18={'star_system_name':'Stanton','planet_name':'ArcCorp','city_name':'Area18'}
LIVE={'location_names':('Stanton','Hurston','Lorville'),'actor_uec_balance':1000000,'ship_class':'TEST_Hauler'}
BOTH={'minutes':None,'trade':True}


def session(*done):
    return Session(started=1.0,ended=2.0,played=3600.0,contracts=[{'title':t,'payout':p,**({'seconds':s} if s else {})} for t,p,s in done])


class ParseTests(unittest.TestCase):
    def test_questions(self):
        for text,minutes,trade in (('should I run missions or trade?',None,True),('Nexus, what pays best for the next hour?',60,True),
                                   ('is hauling or bounties better',None,True),('what is the best way to make money in 90 minutes',90,True),
                                   ('which contract pays the most',None,False),('what are my best paying missions',None,False)):
            with self.subTest(text=text):self.assertEqual(parse(text),{'minutes':minutes,'trade':trade})

    def test_plan_questions(self):
        for text,minutes in (('plan my next two hours',120),('plan my evening',None)):
            with self.subTest(text=text):self.assertEqual(parse(text),{'minutes':minutes,'trade':True,'plan':True,'scu':None,'contracts':True})

    def test_other_questions(self):
        for text in ('what should I do next','best run from here with 96 SCU','which ship makes the most money','plan my route','find me a mission',
                     'how much did I make tonight','what contracts did I finish','best ship for trade','','/efficiency bounty','x'*161,None):
            with self.subTest(text=text):self.assertIsNone(parse(text))

    def test_route_and_wake(self):
        self.assertEqual(route('should I run missions or trade?'),('work',BOTH))
        self.assertEqual(route('best run from here with 96 SCU')[0],'trade')
        self.assertIsNotNone(wake_command('what pays best',('low confidence',)))   # read-only


class SecondsTests(unittest.TestCase):
    def play(self,frames):
        t=Tracker(clock=lambda:1000.0)
        for stamp,values in frames:t.update(values,stamp)
        return t.current().contracts

    def test_tracked_time_until_done_not_after(self):
        on={'contract_title':'Bounty','contract_id':'a','contract_total':1,'actor_uec_balance':100}
        frames=[(s,{**on,'contract_done':0}) for s in range(0,310,10)]+[(s,{**on,'contract_done':1}) for s in range(310,600,10)]
        self.assertEqual(self.play(frames),[{'title':'Bounty','payout':0,'seconds':310}])
        self.assertEqual(self.play(frames+[(600,{**on,'contract_done':0})]),[])
        again=self.play(frames+[(600,{**on,'contract_done':0}),(610,{**on,'contract_done':0}),(620,{**on,'contract_done':1})])
        self.assertEqual(again[0]['seconds'],330)   # reopened objectives keep the time already spent

    def test_time_follows_the_tracked_contract_and_payout(self):
        a={'contract_title':'A','contract_id':'a'};b={'contract_title':'B','contract_id':'b'}
        frames=[(s,{**a,'actor_uec_balance':100}) for s in range(0,130,10)]+[(s,{**b,'actor_uec_balance':100}) for s in range(130,200,10)]+[(200,{**b,'actor_uec_balance':600})]
        self.assertEqual(self.play(frames),[])   # the rise came more than a minute after A stopped
        frames=[(s,{**a,'actor_uec_balance':100}) for s in range(0,130,10)]+[(130,{'actor_uec_balance':100}),(140,{'actor_uec_balance':900})]
        self.assertEqual(self.play(frames),[{'title':'A','payout':800,'seconds':130}])

    def test_gaps_and_short_times_are_not_counted(self):
        a={'contract_title':'A','contract_id':'a','actor_uec_balance':100}
        self.assertEqual(self.play([(0,a),(20,a),(90,a),(100,{'actor_uec_balance':300})]),[{'title':'A','payout':200}])

    def test_saved_and_validated(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'log.json';save([session(('A',5,120),('B',6,0))],path)
            self.assertEqual(load(path)[0].contracts,[{'title':'A','payout':5,'seconds':120},{'title':'B','payout':6}])
        raw=session(('A',5,120)).to_dict()
        for bad in (1,-5,'120',1e9,True):
            raw['contracts'][0]['seconds']=bad
            self.assertIsNone(Session.from_dict(raw),bad)


class ReplyTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.folder=Path(folder.name);self.kb=Knowledge(self.folder/'kb.sqlite');self.now=time.time()
        self.log=[session(('Bounty',30000,1800),('Bounty',30000,1800),('Bounty',30000,1800),('Delivery',50000,6000),('Escort',9000,0),('Unpaid',0,600))]

    def stock(self,saved=600):
        import json
        path=self.folder/'s.json';path.write_text(json.dumps({'ships':[{'name':'Hauler','class_name':'TEST_Hauler','cargo_capacity':100,'version':'4.5'}]}));self.kb.ingest(path)
        rows=[{'terminal_name':'L19 Lorville','price_buy':100,'price_sell':0,'scu_buy':500,'status_buy':1,**LORVILLE},
              {'terminal_name':'TDD Area18','price_buy':0,'price_sell':500,'scu_sell':500,'scu_sell_stock':500,'status_sell':1,**AREA18}]
        save_quotes(self.kb,'Gold',[{'commodity_name':'Gold','game_version':'4.5','date_modified':self.now-7200,**r} for r in rows],now=self.now-saved)

    def ask(self,question='should I run missions or trade?',values=LIVE,log=None,**kw):
        return reply(self.kb,parse(question),values,self.log if log is None else log,now=self.now,**kw)

    def test_grouping(self):
        groups=contracts(self.log)
        self.assertEqual([g['title'] for g in groups],['Bounty','Delivery','Escort'])
        self.assertEqual((groups[0]['hourly'],groups[0]['minutes'],groups[0]['count']),(60000,30,3));self.assertIsNone(groups[2]['hourly'])

    def test_break_even_when_travel_time_unknown(self):
        self.stock();text=self.ask()
        self.assertIn('best contract so far is Bounty: about 60,000 aUEC an hour, typically 30,000 aUEC in 30 minutes (3 finished)',text)
        self.assertIn('100 SCU of Gold from L19 Lorville to TDD Area18, about 40,000 aUEC profit',text)
        self.assertIn('only if the whole run takes under 40 minutes',text);self.assertIn('reported 2 hours ago',text)
        self.assertIn('Delivery',text);self.assertIn('Escort: typically 9,000 aUEC, no time recorded',text)
        spoken=self.ask(spoken=True)
        self.assertIn('under 40 minutes',spoken);self.assertNotIn('\n',spoken);self.assertNotIn('Delivery',spoken)

    def test_known_travel_time(self):
        self.stock()
        for trips,winner in (({('Lorville','Area18'):[1200]*3},'trading'),({('Lorville','Area18'):[3600]*3},'the contract')):
            text=self.ask(trips=trips)
            self.assertIn('median of your 3 trips',text);self.assertIn(winner+' pays more',text)
        self.assertIn('do not know the travel time',self.ask(trips={('Lorville','Area18'):[1200]*2}))
        with self.kb.connect() as db:
            db.execute('CREATE TABLE plan_legs (origin TEXT, destination TEXT, minutes REAL NOT NULL)');db.execute("INSERT INTO plan_legs VALUES ('Lorville','Area18',10)")
        self.assertIn('in 10 minutes of travel (your saved time), about 240,000 aUEC an hour',self.ask())

    def test_time_budget_fuel_and_contracts_only(self):
        self.stock();text=self.ask('which contract pays best in 90 minutes',{**LIVE,'quantum_fuel_pct':8.0})
        self.assertIn('In 90 minutes that is about 3 runs, 90,000 aUEC.',text);self.assertNotIn('Gold',text);self.assertIn('Refuel first: quantum 8%.',text)
        self.assertIn('usually takes longer than 10 minutes',self.ask('what pays best in 10 minutes'))

    def test_missing_data_is_said(self):
        self.assertIn('no paid contracts in your session log yet',self.ask(log=[]))
        self.assertIn('while game telemetry shows where you are',self.ask(values={}))
        self.stock(saved=3*86400);self.assertIn('more than a day old',self.ask())
        self.assertIn('Only 1 timed run behind',self.ask(log=[session(('Bounty',30000,1800))]))
        self.assertIn('I have no time for it yet',self.ask(log=[session(('Bounty',30000,0))]))

    def test_activity_ledger(self):
        record(self.kb,'4.5','mining','Prospector','Daymar','30','50000','0','completed')
        self.assertIn('From your activity records (4.5): mining 100,000 aUEC an hour over 1 run.',self.ask(log=[]))


if __name__=='__main__':unittest.main()
