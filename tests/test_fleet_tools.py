import tempfile,unittest,json,io
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge,answer
from sc_copilot.wiki_refresh import fetch_category,export_categories_delta
from sc_copilot.telemetry_check import probe

class FleetTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.kb=Knowledge(self.root/'db.sqlite')
        p=self.root/'kb.json';p.write_text(json.dumps({'locations':[{'name':'A'},{'name':'B'}],'ships':[{'name':'Ship'}],'items_Shield':[{'name':'One','size':1,'version':'v','shield':{'max_health':100}},{'name':'Two','size':1,'version':'v','shield':{'max_health':200}},{'name':'Old','size':1,'version':'old','shield':{'max_health':900}}]}));self.kb.ingest(p)
    def ask(self,s):return answer(s,self.kb,None)
    def test_fields_and_rank(self):
        self.assertIn('items_Shield',self.ask('/item-categories'));self.assertIn('shield.max_health: 3/3',self.ask('/item-fields Shield'))
        out=self.ask('/item-find Shield | shield.max_health | desc | 1 | v');self.assertLess(out.index('Two:'),out.index('One:'));self.assertNotIn('Old:',out)
        self.assertIn('100',self.ask('/item-compare Shield | One | Two | shield.max_health'))
        self.assertIn('matching known',self.ask('/item-compare Shield | Old | Two | shield.max_health'))
    def test_pledge_org(self):
        self.ask('/pledge-set Test pledge | USD | 50.10 | buyback');self.assertIn('USD 50.10 (buyback)',self.ask('/pledges'));self.assertIn('40.00',self.ask('/ccu-estimate 50 | 100 | 10'))
        self.ask('/org-set Test org | Pilot');self.assertIn('Test org: Pilot',self.ask('/orgs'))
    def test_threat_expiration(self):
        with patch('sc_copilot.fleet_tools.now_stamp',return_value=1000):
            self.ask('/threat-report A | high | 1 | Player observation');self.assertIn('high concern',self.ask('/threats A'))
        with patch('sc_copilot.fleet_tools.now_stamp',return_value=1061):self.assertIn('expired',self.ask('/threats A'))
        self.ask('/threat-clear A');self.assertIn('no local report',self.ask('/threats A'))
    def test_maintenance(self):
        self.ask('/condition-set Ship | Cooler | 25 | 30');self.assertIn('REVIEW/REPAIR REMINDER',self.ask('/maintenance Ship'))
        self.assertIn('0–100',self.ask('/condition-set Ship | Cooler | 105 | 30'))
    def test_crew_reassignment(self):
        self.ask('/crew-set Pilot | Alice');self.ask('/crew-ready Pilot | ready');self.assertIn('Alice — ready',self.ask('/crew-board'))
        self.ask('/crew-set Pilot | Bob');self.assertIn('Bob — unknown',self.ask('/crew-board'))
        self.ask('/crew-set Pilot | Alice');self.assertIn('Alice — unknown',self.ask('/crew-board'))
    def test_contextual_crew_briefing(self):
        from sc_copilot.fleet_tools import crew_briefing
        self.assertIn('no local role assignments',crew_briefing(self.kb,now=1000)[0][1])
        for role,player in [('Pilot','Private A'),('Engineer','Private B'),('Gunner','Private C'),('Medic','Private D')]:
            self.ask(f'/crew-set {role} | {player}')
        with patch('sc_copilot.fleet_tools.now_stamp',return_value=1000):
            self.ask('/crew-ready Pilot | ready')
            self.ask('/crew-ready Engineer | offline')
        with patch('sc_copilot.fleet_tools.now_stamp',return_value=100):
            self.ask('/crew-ready Gunner | ready')
        lines=crew_briefing(self.kb,now=1001)
        self.assertEqual(lines[1][0],'engineer')
        self.assertIn('Engineer: manually reported offline',lines[1][1])
        self.assertIn('Gunner: current readiness unknown',lines[2][1])
        self.assertIn('Medic: current readiness unknown',lines[3][1])
        self.assertEqual(lines[4][0],'veteran')
        self.assertIn('Pilot: manually reported ready',lines[4][1])
        self.assertNotIn('Private',str(lines))
        self.assertIn('Pilot: current readiness unknown',str(crew_briefing(self.kb,now=1901)))
        self.ask('/crew-set Pilot | Replacement')
        self.assertIn('Pilot: current readiness unknown',str(crew_briefing(self.kb,now=1001)))

    def test_crew_briefing_is_bounded(self):
        from sc_copilot.fleet_tools import crew_briefing
        for i in range(7):self.ask(f'/crew-set Role {i} | Person {i}')
        lines=crew_briefing(self.kb,now=1000)
        self.assertEqual(len(lines),7)
        self.assertIn('Additional role assignments omitted',lines[-1][1])
        self.assertNotIn('Person',str(lines))

    def test_trip(self):
        self.ask('/leg-set A | B | 10');self.assertIn('15,000.00',self.ask('/trip-estimate A | B | 4000 | 1500 | 500 | 10'));self.assertIn('No connected',self.ask('/trip-estimate B | A | 1000 | 0 | 0 | 10'))
    def test_callouts_and_probe(self):
        self.ask('/profile-set persona | military');self.assertIn('Flight lead',self.ask('/callout disconnect'))
        def offline(*a,**kw):raise OSError()
        self.assertIn('unavailable',probe(offline))
    def test_wiki_categories(self):
        class Opener:
            def __init__(self,bad=False):self.bad=bad
            def open(self,req,timeout):
                row={'uuid':'x','name':'Item','type':'Shield','version':'old' if self.bad else 'v'}
                return io.BytesIO(json.dumps({'data':[row],'meta':{'current_page':1,'last_page':1,'total':1}}).encode())
        self.assertEqual(len(fetch_category('items_Shield','v',opener=Opener(),pause=0)),1)
        with self.assertRaises(ValueError):fetch_category('items_Shield','v',opener=Opener(True),pause=0)
        p=self.root/'delta.json';self.assertIn('No knowledge changed',export_categories_delta(self.kb,['items_Shield','locations'],'v',p,opener=Opener()));self.assertEqual(len(json.loads(p.read_text())['categories']),2)
        with self.assertRaises(ValueError):fetch_category('https://bad.test','v',opener=Opener())
        p=self.root/'bad.json'
        with self.assertRaises(ValueError):export_categories_delta(self.kb,['items_Shield'],'v',p,opener=Opener(True))
        self.assertFalse(p.exists())
    def test_shared_crew_report(self):
        from sc_copilot.fleet_tools import export_crew_board,review_crew_board
        self.ask('/crew-set Pilot | Alice');self.ask('/crew-ready Pilot | ready');p=self.root/'crew.json'
        self.assertIn('Exported 1',export_crew_board(self.kb,p));self.ask('/crew-set Pilot | Bob')
        self.assertIn('Alice — ready',review_crew_board(p));self.assertIn('Bob — unknown',self.ask('/crew-board'))
        data=json.loads(p.read_text());data['crew'].append(data['crew'][0]);p.write_text(json.dumps(data))
        with self.assertRaises(ValueError):review_crew_board(p)
    def test_briefing_records(self):
        self.ask('/profile-set ship | Ship');self.ask('/profile-set location | A');self.ask('/threat-report A | medium | 10 | Observed');self.ask('/condition-set Ship | Cooler | 25 | 30');out=self.ask('/briefing');self.assertIn('Player-reported medium',out);self.assertIn('REVIEW/REPAIR REMINDER',out)
