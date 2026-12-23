import unittest
from sc_copilot import official_telemetry as official
from sc_copilot.actor_situation import plain,Contracts,describe,project as situation
from sc_copilot.live_telemetry import LiveState,present,project


def message():
    return official.response_class()()

def located(msg,*names,jurisdiction=None,armistice=False,crime=0):
    loc=msg.actor.state.location
    for n in names:loc.hierarchy.add(id='rec_'+n.replace(' ','_'),display_name=n)
    if jurisdiction:loc.jurisdiction.display_name=jurisdiction
    loc.armistice_zone=armistice;msg.actor.state.crime_stat=crime
    return msg


class ProjectionTests(unittest.TestCase):
    def test_location_law_and_crime(self):
        msg=located(message(),'Stanton','Hurston','Lorville',jurisdiction='Hurston Dynamics',armistice=True,crime=2)
        values=project(msg)
        self.assertEqual(values['location_names'],('Stanton','Hurston','Lorville'))
        self.assertEqual((values['jurisdiction'],values['armistice_zone'],values['crime_stat']),('Hurston Dynamics',True,2))

    def test_absent_and_dirty_values(self):
        self.assertEqual(situation(message(),present),{})
        msg=message();msg.actor.state.seat_name='x'
        self.assertEqual(situation(msg,present),{'crime_stat':0})   # Documented 0 when none.
        msg=located(message(),'Stanton','bad\x07name','   ')
        msg.actor.state.location.hierarchy.add(id='rec_only')
        self.assertEqual(situation(msg,present)['location_names'],('Stanton','rec____','rec_only'))
        msg.actor.state.crime_stat=99
        self.assertNotIn('crime_stat',situation(msg,present))

    def test_quantum_travel(self):
        msg=message();qt=msg.vehicle.state.quantum_travel
        qt.state=4;qt.destination.display_name='Everus Harbor';qt.eta_seconds=42.26;qt.remaining_distance_m=1.5e9
        values=situation(msg,present)
        self.assertEqual((values['qt_state'],values['qt_destination'],values['qt_eta_s'],values['qt_remaining_km']),('traveling','Everus Harbor',42.3,1500000.0))
        qt.eta_seconds=float('nan');self.assertNotIn('qt_eta_s',situation(msg,present))


class ContractTests(unittest.TestCase):
    def test_details_kept_per_revision(self):
        c=Contracts();msg=message();tracked=msg.actor.state.tracked_contract
        tracked.revision=3;d=tracked.details;d.title='Deliver cargo';d.current_objective.text='Deliver 3/5 boxes to Area18'
        d.objectives_completed=1;d.objectives_total=4;d.ends_at_unix_ms=1_000_000;d.contract_id='091ffb61';d.giver_name='Covalex'
        first=c.update(msg,present)
        self.assertEqual((first['contract_id'],first['contract_giver']),('091ffb61','Covalex'))
        self.assertEqual(first['contract_title'],'Deliver cargo');self.assertEqual(first['contract_done'],1)
        msg.actor.state.tracked_contract.ClearField('details')
        self.assertEqual(c.update(msg,present),first)              # Same revision without details: keep.
        msg.actor.state.tracked_contract.revision=4
        self.assertEqual(c.update(msg,present),{})                 # New revision, details pending.
        msg.actor.state.ClearField('tracked_contract');msg.actor.state.seat_name='x'
        self.assertEqual(c.update(msg,present),{})

    def test_invalid_counts_dropped(self):
        msg=message();d=msg.actor.state.tracked_contract.details;d.title='T';d.objectives_completed=5;d.objectives_total=2
        self.assertEqual(Contracts().update(msg,present),{'contract_title':'T'})

    def test_starstrings_notes_and_colour_tags_are_left_out(self):
        msg=message();d=msg.actor.state.tracked_contract.details
        d.title='Salvager Needed (Small) <EM4>[-50/100 Rep] [BP]*</EM4>';d.current_objective.text='Scan the <EM4>asteroid</EM4>'
        self.assertEqual(Contracts().update(msg,present),{'contract_title':'Salvager Needed (Small)','contract_objective':'Scan the asteroid'})
        self.assertEqual(plain('Report [Urgent]'),'Report [Urgent]')

    def test_forwarder_reads_contract_from_skipped_frames(self):
        class Clock:
            now=100.0
            def __call__(self):return self.now
        clock=Clock();state=LiveState();f=official.Forwarder(state,clock=clock)
        msg=message();msg.header.sequence=1;msg.vehicle.state.class_name='AEGS_Gladius';f.handle(msg)
        msg=message();msg.header.sequence=2;msg.vehicle.state.class_name='AEGS_Gladius'
        msg.actor.state.tracked_contract.revision=1;msg.actor.state.tracked_contract.details.title='Bounty'
        clock.now+=0.05;self.assertFalse(f.handle(msg))           # Rate-limited, but details remembered.
        msg=message();msg.header.sequence=3;msg.vehicle.state.class_name='AEGS_Gladius';msg.actor.state.tracked_contract.revision=1
        clock.now+=0.5;self.assertTrue(f.handle(msg))
        self.assertEqual(state.snapshot(clock.now)[1]['contract_title'],'Bounty')
        self.assertIn('Contract: Bounty',state.situation(clock.now))


class DescribeTests(unittest.TestCase):
    def test_lines(self):
        values={'location_names':('Stanton','Hurston','Lorville'),'jurisdiction':'Hurston Dynamics','armistice_zone':True,'crime_stat':1,
                'qt_state':'traveling','qt_destination':'Everus Harbor','qt_eta_s':40.0,'qt_remaining_km':1234.0,
                'contract_title':'Deliver','contract_done':1,'contract_total':3,'contract_ends_ms':10*60000,'contract_objective':'Go'}
        lines=describe(values,now_ms=0)
        self.assertEqual(lines[0],'Location: Stanton > Hurston > Lorville (Hurston Dynamics, armistice zone)')
        self.assertIn('CrimeStat 1',lines[1])
        self.assertEqual(lines[2],'Quantum traveling to Everus Harbor ETA 40s 1,234 km left')
        self.assertEqual(lines[3],'Contract: Deliver (1/3 objectives), 10 min left')
        self.assertEqual(lines[4],'Next objective: Go')
        self.assertIn('time limit passed',describe(values,now_ms=11*60000)[3])
        self.assertEqual(describe({}),[])
        self.assertIn('Telemetry',LiveState().situation())


if __name__=='__main__':unittest.main()
