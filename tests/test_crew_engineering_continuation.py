import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.crew_peer import identity,packet,accept,boards
from sc_copilot.crew_secure import generate_key
from sc_copilot.crew_objectives import validate
from sc_copilot.crew_sync import transmit


class CrewEngineeringTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source=Knowledge(Path(tmp.name)/'source.sqlite')
        self.receiver=Knowledge(Path(tmp.name)/'receiver.sqlite')
        self.private,self.public=identity()
        self.group=generate_key()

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

    def test_context_summary_peer_isolation(self):
        from sc_copilot.crew_objectives import context_summary
        command(self.source,'/crew-set Pilot | Alice')
        command(self.source,'/crew-ready Pilot | ready')
        accept(self.receiver,packet(self.source,self.private,self.group,'Alice'),self.group,self.public)
        command(self.receiver,'/crew-objective-add Navigation | Pilot')
        self.assertIn('unassigned 1',context_summary(self.receiver))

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

    def test_remote_readiness_does_not_satisfy_local_objective(self):
        command(self.source,'/crew-set Pilot | Alice')
        command(self.source,'/crew-ready Pilot | ready')
        accept(self.receiver,packet(self.source,self.private,self.group,'Alice'),self.group,self.public)
        command(self.receiver,'/crew-objective-add Navigation | Pilot')
        self.assertIn('no local role assignment',command(self.receiver,'/crew-objectives'))
        self.assertIn('Pilot: Alice',boards(self.receiver))

    def test_shared_objectives_opt_in_and_isolation(self):
        command(self.source,'/crew-objective-add Survey moon | pilot')
        token=packet(self.source,self.private,self.group,'Alice',share_objectives=True)
        accept(self.receiver,token,self.group,self.public)
        self.assertIn('Survey moon | pilot | planned',boards(self.receiver))
        self.assertNotIn('Survey moon',command(self.receiver,'/crew-objectives'))
        with self.assertRaises(ValueError):accept(self.receiver,token,self.group,self.public)
        # A later legacy-format board explicitly contains no objective snapshot.
        with patch('sc_copilot.crew_peer.time.time',return_value=__import__('time').time()+1):
            legacy=packet(self.source,self.private,self.group,'Alice')
            accept(self.receiver,legacy,self.group,self.public)
        self.assertNotIn('Survey moon',boards(self.receiver))

    def test_shared_objective_overlap_and_source_isolation(self):
        command(self.source,'/crew-objective-add Survey moon | pilot')
        command(self.source,'/crew-objective-state 1 | active')
        command(self.receiver,'/crew-objective-add survey MOON | engineer')
        command(self.receiver,'/crew-objective-add Different task | pilot')
        accept(self.receiver,packet(self.source,self.private,self.group,'Alice',share_objectives=True),self.group,self.public)
        before=command(self.receiver,'/crew-objectives')
        report=boards(self.receiver)
        self.assertIn('Potential shared objective overlaps',report)
        self.assertIn('role disagreement, state disagreement',report)
        self.assertIn('Local #1: engineer | planned',report)
        self.assertNotIn('Different task',report)
        self.assertEqual(before,command(self.receiver,'/crew-objectives'))
        command(self.receiver,'/crew-objective-state 1 | active')
        command(self.receiver,'/crew-objective-state 1 | done')
        self.assertNotIn('Potential shared objective overlaps',boards(self.receiver))

    def test_objective_overlaps_same_title_and_distinct_ids(self):
        from sc_copilot.crew_peer import objective_overlaps,overlap_report
        local=[[1,'Survey','pilot','active',100],[2,'Cargo','pilot','planned',100]]
        remote=[('Peer A',[[77,'survey','PILOT','active',100],[1,'Other','pilot','planned',100]]),
                ('Peer B',[[3,'Survey','engineer','active',100]])]
        findings=objective_overlaps(local,remote)
        self.assertEqual(len(findings),1)
        self.assertEqual(findings[0][1],['role disagreement'])
        self.assertEqual(len(findings[0][0]),3)
        self.assertIn('matching role/state declarations',' '.join(overlap_report(local,remote[:1])))
        self.assertEqual(objective_overlaps(local,[('Peer A',[[1,'Other','pilot','planned',100]])]),[])

    def test_integrated_crew_briefing_readonly_and_peer_disagreement(self):
        from sc_copilot.intelligence import route_question
        command(self.receiver,'/crew-set Pilot | Private player')
        command(self.receiver,'/crew-ready Pilot | ready')
        command(self.receiver,'/crew-objective-add Survey moon | Pilot')
        command(self.receiver,'/crew-objective-add Repair ship | Engineer')
        command(self.source,'/crew-objective-add Survey moon | Gunner')
        command(self.source,'/crew-objective-state 1 | active')
        accept(self.receiver,packet(self.source,self.private,self.group,'Private sender',share_objectives=True),self.group,self.public)
        before=command(self.receiver,'/crew-objectives')
        report=command(self.receiver,'/crew-operation-briefing')
        for phrase in ('Local open objectives: 2 (0 active, 2 planned)','ready 1, unassigned 1','1/1 within time window','role/state disagreements: 1','REVIEW: resolve potential shared objective disagreements'):
            self.assertIn(phrase,report)
        self.assertLess(report.index('Repair ship'),report.index('Survey moon'))
        self.assertNotIn('Private player',report)
        self.assertNotIn('Private sender',report)
        self.assertEqual(before,command(self.receiver,'/crew-objectives'))
        self.assertIn('Offline advisor (/crew-operation-briefing)',route_question(self.receiver,'brief me on crew objectives',{}))
        with patch('sc_copilot.crew_objectives.time.time',return_value=__import__('time').time()+3601):
            report=command(self.receiver,'/crew-operation-briefing')
        self.assertIn('0/1 within time window',report)
        self.assertIn('role/state disagreements: 0',report)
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
        accept(self.receiver,packet(self.source,self.private,self.group,'Peer',share_objectives=True),self.group,self.public)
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

    def test_completed_objectives_not_shared(self):
        command(self.source,'/crew-objective-add Survey moon | pilot')
        command(self.source,'/crew-objective-state 1 | active')
        command(self.source,'/crew-objective-state 1 | done')
        accept(self.receiver,packet(self.source,self.private,self.group,'Alice',share_objectives=True),self.group,self.public)
        self.assertNotIn('Survey moon',boards(self.receiver))

    def test_invalid_shared_objectives(self):
        for rows in ([[1,'title','role','done',100]],
                     [[1,'title','role','active',100],[1,'title','role','planned',100]],
                     [[True,'title','role','active',100]],
                     [[1,'title','role','active',float('nan')]]):
            with self.assertRaises(ValueError):validate(rows,100)

    def test_retry_backoff_and_recovery(self):
        class Clock:
            now=0
            waits=[]
            def is_set(self):return False
            def wait(self,seconds):self.waits.append(seconds);self.now+=seconds
        class Socket:
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def settimeout(self,seconds):pass
            def sendall(self,raw):pass
        clock=Clock()
        with patch('sc_copilot.crew_sync.time.monotonic',side_effect=lambda:clock.now), \
             patch('sc_copilot.crew_sync.socket.create_connection',side_effect=[OSError(),OSError(),Socket()]):
            report=transmit(self.source,'127.0.0.1',self.private,self.group,'Alice',clock,seconds=4,interval=1)
        self.assertEqual(clock.waits,[1,2,1])
        self.assertIn('1 sent, 2 connection failures',report)
        self.assertIn('1 recovered interruptions',report)

    def test_sync_cancelled_during_snapshot_generation(self):
        from threading import Event
        stop=Event()
        def cancelled(*args,**kwargs):
            stop.set()
            return b'fixture'
        with patch('sc_copilot.crew_sync.packet',side_effect=cancelled), \
             patch('sc_copilot.crew_sync.socket.create_connection') as connection:
            report=transmit(self.source,'127.0.0.1',self.private,self.group,'Alice',stop)
        connection.assert_not_called()
        self.assertIn('End: cancelled; 0 attempts',report)

    def test_sync_delivery_diagnostics(self):
        class Clock:
            now=0
            def is_set(self):return False
            def wait(self,seconds):self.now+=seconds
        class Socket:
            def __init__(self,fail=False):self.fail=fail
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def settimeout(self,seconds):pass
            def sendall(self,raw):
                if self.fail:raise OSError('send failed')
        clock=Clock()
        with patch('sc_copilot.crew_sync.time.monotonic',side_effect=lambda:clock.now), \
             patch('sc_copilot.crew_sync.socket.create_connection',side_effect=[OSError(),Socket(True),Socket()]):
            report=transmit(self.source,'127.0.0.1',self.private,self.group,'Alice',clock,seconds=30,interval=1,max_attempts=3)
        for phrase in ('1 sent, 2 connection failures','1 recovered interruptions','End: attempt limit; 3 attempts','1 connect failures, 1 send failures','longest unsuccessful streak 2','trailing unsuccessful streak 0','Receiver acceptance not confirmed'):
            self.assertIn(phrase,report)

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
