import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.crew_objectives import validate


class CrewEngineeringTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source=Knowledge(Path(tmp.name)/'source.sqlite')
        self.receiver=Knowledge(Path(tmp.name)/'receiver.sqlite')

    def test_context_summary_privacy_and_freshness(self):
        from sc_copilot.crew_objectives import context_summary
        self.assertEqual(context_summary(self.receiver,1000),'')
        command(self.receiver,'/crew-set Pilot | Private player')
        with patch('sc_copilot.fleet_tools.now_stamp',return_value=1000):
            command(self.receiver,'/crew-ready Pilot | ready')
        command(self.receiver,'/crew-objective-add Private title | Pilot')
        command(self.receiver,'/crew-objective-add Another title | Engineer')
        command(self.receiver,'/crew-objective-state 1 | active')
        before=command(self.receiver,'/crew-objectives')
        result=context_summary(self.receiver,1001)
        self.assertIn('2 open objectives, 1 active',result)
        self.assertIn('ready 1, unassigned 1',result)
        for private in ('Private player','Private title','Another title'):
            self.assertNotIn(private,result)
        self.assertIn('unknown 1',context_summary(self.receiver,1901))
        self.assertEqual(before,command(self.receiver,'/crew-objectives'))

    def test_objective_lifecycle(self):
        self.assertIn('#1 planned',command(self.source,'/crew-objective-add Review ship | engineer'))
        self.assertIn('Invalid objective transition',command(self.source,'/crew-objective-state 1 | done'))
        self.assertIn('marked active',command(self.source,'/crew-objective-state 1 | active'))
        self.assertIn('marked done',command(self.source,'/crew-objective-state 1 | done'))
        self.assertIn('Review ship | engineer | done',command(self.source,'/crew-objectives'))
        self.assertIn('Invalid objective transition',command(self.source,'/crew-objective-state 1 | active'))

    def test_objective_role_readiness_freshness_and_ambiguity(self):
        command(self.source,'/crew-objective-add Review ship | engineer')
        self.assertIn('no local role assignment',command(self.source,'/crew-objectives'))
        command(self.source,'/crew-set Engineer | Alice')
        self.assertIn('role readiness unknown or stale',command(self.source,'/crew-objectives'))
        with patch('sc_copilot.fleet_tools.now_stamp',return_value=1000):
            command(self.source,'/crew-ready Engineer | ready')
        with patch('sc_copilot.crew_objectives.time.time',return_value=1001):
            report=command(self.source,'/crew-objectives')
            self.assertIn('role manually reported ready; verify now',report)
            self.assertNotIn('Alice',report)
        with patch('sc_copilot.crew_objectives.time.time',return_value=1901):
            self.assertIn('role readiness unknown or stale',command(self.source,'/crew-objectives'))
        with patch('sc_copilot.fleet_tools.now_stamp',return_value=1901):
            command(self.source,'/crew-ready Engineer | offline')
        with patch('sc_copilot.crew_objectives.time.time',return_value=1902):
            self.assertIn('role manually reported offline',command(self.source,'/crew-objectives'))
            command(self.source,'/crew-set engineer | Bob')
            self.assertIn('ambiguous local role assignments',command(self.source,'/crew-objectives'))
        command(self.source,'/crew-objective-state 1 | active')
        command(self.source,'/crew-objective-state 1 | done')
        report=command(self.source,'/crew-objectives')
        self.assertIn('Review ship | engineer | done',report)
        self.assertNotIn('ambiguous local role assignments',report)

    def test_integrated_crew_briefing_readonly_local_only(self):
        from sc_copilot.intelligence import route_question
        command(self.receiver,'/crew-set Pilot | Private player')
        command(self.receiver,'/crew-ready Pilot | ready')
        command(self.receiver,'/crew-objective-add Survey moon | Pilot')
        command(self.receiver,'/crew-objective-add Repair ship | Engineer')
        command(self.source,'/crew-objective-add Survey moon | Gunner')
        command(self.source,'/crew-objective-state 1 | active')
        before=command(self.receiver,'/crew-objectives')
        report=command(self.receiver,'/crew-operation-briefing')
        for phrase in ('Local open objectives: 2 (0 active, 2 planned)','ready 1, unassigned 1'):
            self.assertIn(phrase,report)
        self.assertLess(report.index('Repair ship'),report.index('Survey moon'))
        self.assertNotIn('Private player',report)
        self.assertNotIn('Private sender',report)
        self.assertEqual(before,command(self.receiver,'/crew-objectives'))
        self.assertIn('Offline advisor (/crew-operation-briefing)',route_question(self.receiver,'brief me on crew objectives',{}))
        with patch('sc_copilot.crew_objectives.time.time',return_value=__import__('time').time()+3601):
            report=command(self.receiver,'/crew-operation-briefing')
        self.assertNotIn('Private sender',report)
        self.assertIn('role readiness unknown or stale',report)

    def test_integrated_crew_briefing_empty_and_bounded(self):
        from sc_copilot.crew_objectives import operation_briefing
        self.assertIn('operational coverage is unknown',operation_briefing(self.receiver))
        with self.receiver.connect() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='crew_objectives'").fetchone())
        for i in range(12):
            command(self.receiver,f'/crew-objective-add Task {i} | Pilot')
        report=operation_briefing(self.receiver)
        self.assertIn('12 (0 active, 12 planned)',report)
        self.assertIn('2 additional local objectives',report)
        self.assertIn('unassigned 12',report)

    def test_native_crew_dashboards_local_freshness_and_privacy(self):
        from sc_copilot.desktop_tools import dashboard
        self.assertEqual(dashboard(self.receiver,'Crew readiness')[1],[])
        self.assertEqual(dashboard(self.receiver,'Crew objectives')[1],[])
        with self.receiver.connect() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='crew_objectives'").fetchone())
        command(self.receiver,'/crew-set Pilot | Private player')
        with patch('sc_copilot.fleet_tools.now_stamp',return_value=1000):
            command(self.receiver,'/crew-ready Pilot | ready')
        command(self.receiver,'/crew-objective-add Navigate | Pilot')
        command(self.receiver,'/crew-objective-add Repair | Engineer')
        command(self.receiver,'/crew-objective-state 1 | active')
        command(self.source,'/crew-objective-add Remote task | Pilot')
        # An old received record must never feed the personal-only dashboard.
        with self.receiver.connect() as db:
            db.execute('CREATE TABLE peer_objectives(fingerprint TEXT,created REAL,body TEXT)')
            db.execute('INSERT INTO peer_objectives VALUES (?,?,?)',('old-peer',1000,'Remote task'))
        with patch('sc_copilot.desktop_tools.time.time',return_value=1001):
            headers,rows=dashboard(self.receiver,'Crew readiness')
            self.assertEqual(headers,('Local role','Declared readiness','Review'))
            self.assertEqual(rows,[('pilot','ready','role manually reported ready; verify now')])
            _,rows=dashboard(self.receiver,'Crew objectives')
            self.assertEqual(rows[0],(1,'Navigate','Pilot','active','role manually reported ready; verify now'))
            self.assertEqual(rows[1][-1],'no local role assignment')
            self.assertNotIn('Remote task',str(rows))
            self.assertNotIn('Private player',str(rows))
        with patch('sc_copilot.desktop_tools.time.time',return_value=1901):
            self.assertEqual(dashboard(self.receiver,'Crew readiness')[1][0][1],'unknown')
        command(self.receiver,'/crew-objective-state 1 | done')
        self.assertEqual(dashboard(self.receiver,'Crew objectives')[1][-1][-1],'Closed objective')

    def scenario(self):
        return {'baseline':{'power':10,'cooling':8,'seconds':1,'heat':3,'shield':0,
                            'shield_max':100,'shield_regen':2,'systems':[
            {'name':'Bus','power':2,'cooling':1,'condition':100,'requires':[],'shield':False},
            {'name':'Shield','power':4,'cooling':2,'condition':100,'requires':['Bus'],'shield':True}]},
            'stages':[{'name':'Normal','seconds':10,'power':None,'cooling':None,'conditions':{}},
                      {'name':'Failure','seconds':10,'power':None,'cooling':2,'conditions':{'Bus':0}},
                      {'name':'Recovery','seconds':10,'power':None,'cooling':8,'conditions':{'Bus':100}}]}

    def test_engineering_timeline_carries_shield_and_heat(self):
        report=command(self.source,'/engineering-timeline '+json.dumps(self.scenario()))
        self.assertIn('Normal | elapsed 10s | shield 20',report)
        self.assertIn('Failure | elapsed 20s | shield 20',report)
        self.assertIn('Shield: dependency unavailable',report)
        self.assertIn('Recovery | elapsed 30s | shield 40 | accumulated modeled heat 10',report)

    def test_engineering_timeline_availability_summary(self):
        obj=self.scenario()
        report=command(self.source,'/engineering-timeline '+json.dumps(obj))
        self.assertIn('Bus: allocated 20s/30s (66.7%); unavailable 10s (unavailable (zero condition): 10s)',report)
        self.assertIn('Shield: allocated 20s/30s (66.7%); unavailable 10s (dependency unavailable: 10s)',report)
        obj['stages'][2]['conditions']['Bus']=10
        report=command(self.source,'/engineering-timeline '+json.dumps(obj))
        self.assertIn('Shield: allocated 20s/30s',report)
        self.assertIn('positive condition values do not establish wear',report)

    def test_fractional_resource_allocation(self):
        from sc_copilot.engineering import simulate
        obj=self.scenario()['baseline']
        obj.update(power=0.3,cooling=0.3)
        obj['systems']=[dict(name=str(i),power=0.1,cooling=0.1,condition=100,requires=[],shield=False) for i in range(3)]
        result=simulate(obj)
        self.assertEqual(result['systems'],[(str(i),'allocated') for i in range(3)])
        self.assertEqual(result['power_remaining'],0)
        self.assertEqual(result['cooling_remaining'],0)
        obj['power']=0.299
        self.assertEqual(simulate(obj)['systems'][-1],('2','insufficient power'))
        obj['power']=0.3;obj['cooling']=0.299
        self.assertEqual(simulate(obj)['systems'][-1],('2','insufficient cooling'))

    def test_engineering_timeline_rejects_invalid_stage(self):
        for conditions in ({'unknown':0},{'Bus':101},{'Bus':0,'bus':1}):
            obj=self.scenario();obj['stages'][1]['conditions']=conditions
            self.assertIn('Advisor input',command(self.source,'/engineering-timeline '+json.dumps(obj)))
        obj=self.scenario();obj['stages'][1]['seconds']=3600
        self.assertIn('Advisor input',command(self.source,'/engineering-timeline '+json.dumps(obj)))


if __name__=='__main__':unittest.main()
