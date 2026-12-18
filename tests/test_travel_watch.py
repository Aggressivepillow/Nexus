import tempfile
import time
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.travel_watch import Tracker,threats_here,URGENT,INFO,PLACE
from sc_copilot.live_telemetry import LiveState
from sc_copilot.notice_priority import select_voice

def f(**kw):
    return {'ship_class':'DRAK_Cutlass_Black',**kw}

def jump(t,start,fuel_start,fuel_end,distance_km,destination='Everus Harbor',steps=3,cut_at=None):
    """Feed one quantum jump: aligning, traveling with shrinking distance, then cooldown."""
    t.update(f(qt_state='aligning',quantum_fuel_pct=fuel_start),start)
    for i in range(steps):
        remaining=distance_km*(1-i/(steps-1))
        t.update(f(qt_state='traveling',qt_destination=destination,quantum_fuel_pct=fuel_start-(fuel_start-fuel_end)*i/steps,qt_remaining_km=remaining),start+1+i)
    if cut_at is not None:t.update(f(qt_state='traveling',quantum_fuel_pct=fuel_end,qt_remaining_km=cut_at),start+1+steps)
    t.update(f(qt_state='cooldown',quantum_fuel_pct=fuel_end),start+2+steps)
    return start+2+steps


class QuantumTests(unittest.TestCase):
    def test_learns_rate_and_reports_range(self):
        t=Tracker();end=jump(t,1,80,76,20e6)
        notices=t.drain(end)
        self.assertEqual(notices[0].message,'Jump done: 20.0 Gm to Everus Harbor used 4.0 percent quantum fuel. About 380.0 Gm of range left at this session\'s rate.')
        self.assertEqual(notices[0].level,INFO)
        self.assertAlmostEqual(t.rate('DRAK_Cutlass_Black'),0.2)
        report=t.report(f(quantum_fuel_pct=50))
        self.assertIn('DRAK_Cutlass_Black: 0.20 percent per Gm (median of 1 jumps)',report)
        self.assertIn('about 250.0 Gm of range',report)

    def test_debrief(self):
        t=Tracker();self.assertEqual(t.debrief(),([],''))
        end=jump(t,1,80,76,20e6);jump(t,end+1,76,74,10e6)
        lines,spoken=t.debrief()
        self.assertEqual(lines,['Travel: 2 measured quantum jumps, 30.0 Gm in total, 6.0 percent quantum fuel used.'])
        self.assertEqual(spoken,'2 quantum jumps, 30.0 Gm.')

    def test_shortfall_warning_once(self):
        t=Tracker();end=jump(t,1,80,76,20e6);t.drain(end)    # 0.2 %/Gm learned.
        t.update(f(qt_state='traveling',quantum_fuel_pct=5,qt_remaining_km=40e6),end+1)
        t.update(f(qt_state='traveling',quantum_fuel_pct=5,qt_remaining_km=39e6),end+2)
        warnings=[n for n in t.drain(end+2) if n.level==URGENT]
        self.assertEqual(len(warnings),1)
        self.assertIn('Quantum fuel 5 percent may not cover this 40.0 Gm jump. About 8 percent needed',warnings[0].message)

    def test_early_stop_uses_distance_travelled(self):
        t=Tracker();end=jump(t,1,80,78,20e6,steps=2,cut_at=10e6)
        self.assertIn('10.0 Gm',t.drain(end)[0].message)

    def test_unusable_jumps_ignored(self):
        t=Tracker();jump(t,1,80,80,20e6)                  # No fuel change.
        jump(t,20,80,79,500)                              # Too short.
        self.assertEqual(t.rates,{})
        t2=Tracker();t2.update(f(qt_state='traveling',quantum_fuel_pct=80,qt_remaining_km=1e7),1)
        t2.update(f(qt_state='traveling',quantum_fuel_pct=79,qt_remaining_km=5e6),9)   # Gap resets the jump.
        t2.update(f(qt_state='cooldown',quantum_fuel_pct=78),10)
        self.assertEqual(t2.rates,{})
        self.assertIn('No completed jumps',t2.report())

    def test_ship_change_drops_jump(self):
        t=Tracker();t.update(f(qt_state='traveling',quantum_fuel_pct=80,qt_remaining_km=1e7),1)
        t.update({'ship_class':'ANVL_Arrow','qt_state':'cooldown','quantum_fuel_pct':50},2)
        self.assertEqual(t.rates,{})


class LawTests(unittest.TestCase):
    def test_arrival_needs_two_frames(self):
        t=Tracker();here=('Stanton','Hurston','Lorville')
        t.update(f(location_names=here),1);self.assertEqual(t.drain(1),())
        t.update(f(location_names=here),2)
        notices=t.drain(2)
        self.assertEqual((notices[0].level,notices[0].place),(PLACE,here))
        t.update(f(location_names=here),3);self.assertEqual(t.drain(3),())

    def test_armistice_and_crimestat(self):
        t=Tracker()
        t.update(f(armistice_zone=True,crime_stat=0),1);t.update(f(armistice_zone=False,crime_stat=0),2)
        self.assertEqual([n.message for n in t.drain(2)],['Left the armistice zone.'])
        t.update(f(armistice_zone=True),3);self.assertEqual(t.drain(3),())     # Cooldown against flapping at the edge.
        t.update(f(crime_stat=2),4)
        self.assertEqual([(n.level,n.message) for n in t.drain(4)],[(URGENT,'CrimeStat now 2.')])
        t.update(f(crime_stat=0),5)
        self.assertEqual([n.message for n in t.drain(5)],['CrimeStat cleared.'])

    def test_stale_urgent_dropped_and_bad_input(self):
        t=Tracker();t.update(f(crime_stat=0),1);t.update(f(crime_stat=1),2)
        self.assertEqual(t.drain(30),())
        t.update(None,40);t.update(f(),float('nan'));self.assertEqual(t.drain(float('nan')),())


class ThreatTests(unittest.TestCase):
    def test_lookup(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        kb=Knowledge(Path(folder.name)/'kb.sqlite')
        self.assertEqual(threats_here(kb,('Stanton','Pyro')),[])
        now=time.time()
        with kb.connect() as db:
            db.execute('CREATE TABLE threat_reports (location TEXT PRIMARY KEY COLLATE NOCASE, level TEXT, note TEXT, observed REAL, expires REAL)')
            db.executemany('INSERT INTO threat_reports VALUES (?,?,?,?,?)',[('Grim HEX','high','Pirates at pads',now,now+1500),('Yela','low','',now,now+600),('Lorville','medium','old',now-900,now-60)])
        lines=threats_here(kb,('Stanton','Crusader','yela','Grim HEX'),now=now)
        self.assertEqual(lines,['Your threat report for Grim HEX: high, expires in 25 min. Pirates at pads','Your threat report for Yela: low, expires in 10 min.'])
        self.assertEqual(threats_here(kb,('Stanton','Hurston','Lorville'),now=now),[])
        self.assertEqual(threats_here(kb,()),[])


class IntegrationTests(unittest.TestCase):
    def test_live_state_and_priority(self):
        s=LiveState(travel_alerts=True)
        s.update(f(crime_stat=0),1);s.update(f(crime_stat=3),2)
        notices=s.drain_travel_notices(2)
        travel=tuple((n.level,n.message) for n in notices)
        self.assertEqual(select_voice(travel=travel,fuel=('Quantum fuel observation: 10% (low).',)),'CrimeStat now 3.')
        self.assertEqual(select_voice(travel=((INFO,'Left the armistice zone.'),),fuel=('Quantum fuel observation: 10% (low).',)),'Quantum fuel observation: 10% (low).')
        self.assertIn('No completed jumps',s.travel_report())
        self.assertIn('off for this session',LiveState().travel_report())
        self.assertEqual(LiveState().drain_travel_notices(),())


if __name__=='__main__':unittest.main()
