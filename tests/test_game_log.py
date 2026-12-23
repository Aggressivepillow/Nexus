"""The live log reader. Lines follow the format of real logs; every name and id here is made up."""
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path

from sc_copilot import game_log
from sc_copilot.game_log import Event,Reader,kill_mark,notice,ship_name

NOW=1_790_000_000.0
ME,FOE='200000000001','300000000002'


def stamp(offset=0):
    return datetime.fromtimestamp(NOW+offset,timezone.utc).strftime('<%Y-%m-%dT%H:%M:%S.000Z> ')

def note(text,offset=0):
    return (stamp(offset)+f'[Notice] <SHUDEvent_OnNotification> Added notification "{text}" [3] to queue. New queue size: 1, '
            'MissionId: [00000000-0000-0000-0000-000000000000], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]')

def wreck(ident='41',name='DRAK_Buccaneer_EA_AI_PIR',owner='0',driver=FOE,reason='Combat',killer=ME,offset=0):
    return (stamp(offset)+f"[Notice] <Vehicle Destroyed> Vehicle '{name}_{ident}' [{ident}] class '{name}' (owner player [{owner}], driver [{driver}]) "
            f"destroyed: reason [{reason}] level [0] -> [2] flags [3936] killer 'Some_Name' [{killer}] authority [1] [Team_CGP4][Vehicle]")

LOGIN=stamp(-500)+f'[Notice] <Expect Incoming Connection> session=0 node_id=0 nickname="Test_Pilot" playerGEID={ME} [Team_Network]'


class NoticeTests(unittest.TestCase):
    def test_visor_messages(self):
        for text,event in (
            ('Contract Accepted:  Pirate Swarm: ',Event('contract-accepted','Pirate Swarm')),
            ('Contract Complete: Haul Ore <EM4>[150/400 Rep] [BP]*</EM4>: ',Event('contract-complete','Haul Ore')),   # StarStrings
            ('Contract Accepted: <EM4>DIRECT</EM4> Haul [100 Rep]: ',Event('contract-accepted','DIRECT Haul')),
            ('Contract Complete: Haul Ore: ',Event('contract-complete','Haul Ore')),
            ('Contract Failed: Haul Ore',Event('contract-failed','Haul Ore')),
            ('New Objective: Go to HUR-L1',Event('objective-new','Go to HUR-L1')),
            ('Entering Armistice Zone - Combat Prohibited: ',Event('armistice-enter')),
            ('Leaving Armistice Zone - Caution Advised: ',Event('armistice-leave')),
            ('Entered Monitored Space: ',Event('monitored-enter')),
            ('Entered Crusader Industries Jurisdiction: ',Event('jurisdiction','Crusader Industries')),
            ('Standby, Local Emergency Services Are En Route: ',Event('rescue')),
            ('Hangar Request Completed: ',Event('hangar-ready')),
            ('Severe Injury Detected - Left arm - Tier 1 Treatment Required ',Event('injury','left arm',1,'severe')),
            ('Bleeding: You are bleeding and will continue to lose health over time.',Event('bleeding')),
            ('Fined 1500 UEC: ',Event('fined',amount=1500)),
        ):
            with self.subTest(text):self.assertEqual(notice(text),event)

    def test_hints_and_empty_names_say_nothing(self):
        for text in ('Exiting Armistice Zone: You have left the confines of the Armistice Zone','Monitored Space: Local security forces uphold it.',
                     'Medical Bed: The bed has restored your health. Use the Treatment tab to heal injuries',
                     "You have joined channel 'Ship : Someone'.",'Contract Accepted: : ',''):
            with self.subTest(text):self.assertIsNone(notice(text))

    def test_names_are_cleaned_and_short(self):
        event=notice('Contract Accepted: <b>Job</b> \u202e`rm`'+' very long'*30)
        self.assertLessEqual(len(event.name),70);self.assertNotRegex(event.name,'[<>`\u202e]')

    def test_ship_names(self):
        self.assertEqual(ship_name('DRAK_Buccaneer_EA_AI_PIR'),'Buccaneer')
        self.assertEqual(ship_name('ANVL_Hornet_F7CR_PU_AI_UEE_Warlord'),'Hornet F7CR')
        self.assertEqual(ship_name('AEGS_Sabre_Raven',lambda c:{'AEGS_Sabre_Raven':'Sabre Raven X'}.get(c)),'Sabre Raven X')
        self.assertEqual(ship_name("x' OR 1"),'')


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'Game.log'
        self.reader=Reader(self.path,clock=lambda:NOW)

    def write(self,*lines,mode='ab',end='\r\n'):
        with self.path.open(mode) as f:f.write(''.join(l+end for l in lines).encode())

    def test_joining_a_running_game_skips_the_past_and_learns_who_plays(self):
        self.write(LOGIN,note('Contract Accepted: Old Job: '))
        self.assertEqual(self.reader.poll(),[])
        self.write(note('Contract Accepted: New Job: '),wreck())
        self.assertEqual([e.kind for e in self.reader.poll()],['contract-accepted','kill'])
        self.assertEqual(self.reader.poll(),[]);self.assertEqual(self.reader.status,'reading')

    def test_half_written_and_two_line_messages(self):
        self.write(LOGIN);self.reader.poll()
        line=note('Contract Complete: Haul Ore: ')
        self.write(line[:90],end='');self.assertEqual(self.reader.poll(),[])
        self.write(line[90:]);self.assertEqual(self.reader.poll(),[Event('contract-complete','Haul Ore')])
        whole=note('Joined hangar queue.\nYour place: 3. Max. estimated wait: 60 s.')
        first,second=whole.split('\n');self.write(first,stamp()+second,note('Hangar Request Completed: '))
        self.assertEqual([(e.kind,e.amount) for e in self.reader.poll()],[('hangar-queue',3),('hangar-ready',0)])

    def test_a_new_game_start_replaces_the_file(self):
        self.write(LOGIN,'x'*4000);self.reader.poll()
        self.write(LOGIN,note('Contract Failed: Job: '),mode='wb')
        self.assertEqual([e.kind for e in self.reader.poll()],['contract-failed'])

    def test_missing_file_then_a_first_start(self):
        self.assertEqual(self.reader.poll(),[]);self.assertEqual(self.reader.status,'missing')
        self.write(LOGIN,wreck());self.assertEqual([e.kind for e in self.reader.poll()],['kill'])

    def test_old_lines_are_not_news(self):
        self.write(LOGIN);self.reader.poll()
        self.write(note('Contract Accepted: Job: ',offset=-60));self.assertEqual(self.reader.poll(),[])

    def test_a_huge_backlog_and_line_stay_bounded(self):
        self.write(LOGIN);self.reader.poll()
        self.write('y'*(game_log.MAX_LINE*3));self.write('z'*(game_log.BACKLOG+10))
        self.reader.poll()
        self.assertGreater(self.reader.offset,game_log.BACKLOG);self.assertLessEqual(len(self.reader.partial),game_log.MAX_LINE)

    def test_whose_ship_it_was(self):
        self.reader.player=ME
        def kinds(*lines):return [(e.kind,e.extra) for e in self.reader.feed(lines)]
        self.assertEqual(kinds(wreck('1')),[('kill','combat')])
        self.assertEqual(kinds(wreck('1')),[])                                               # the same wreck again
        self.assertEqual(kinds(wreck('2',driver=ME,killer=FOE)),[('ship-lost','combat')])
        self.assertEqual(kinds(wreck('3',driver=ME,reason='Collision')),[('ship-lost','collision')])
        self.assertEqual(kinds(wreck('4',owner=ME,driver='0',killer=FOE)),[('ship-lost','combat')])
        self.assertEqual(kinds(wreck('5',killer='999')),[])                                  # somebody else's fight
        self.reader.player=None;self.assertEqual(kinds(wreck('6')),[])

    def test_events_carry_no_handles(self):
        self.reader.player=ME
        for event in self.reader.feed([wreck('1'),note("You have joined channel 'X : Test_Pilot'.")]):self.assertNotIn('Name',repr(event));self.assertNotIn('Test_Pilot',repr(event))

    def test_a_kill_counts_once_in_achievements(self):
        from sc_copilot.achievements import Progress
        progress=Progress(Path(self.tmp.name)/'a.sqlite3');mark=kill_mark(Event('kill','X',token='77'))
        self.assertEqual(progress.record([mark])[1],1);self.assertEqual(progress.record([mark])[1],0)
        self.assertIsNone(kill_mark(Event('rescue')))


if __name__=='__main__':unittest.main()
