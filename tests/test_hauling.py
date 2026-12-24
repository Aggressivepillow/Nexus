import tempfile
import unittest
from pathlib import Path

from sc_copilot import game_log,hauling

NOW=1_800_000_000.0
STAMP='<2027-01-15T08:00:00.000Z> [Notice] '


def note(text,mission='m1',objective=''):
    return (f'{STAMP}<SHUDEvent_OnNotification> Added notification "{text}: " [7] to queue. New queue size: 1, '
            f'MissionId: [{mission}], ObjectiveId: [{objective}] [Team_CoreGameplayFeatures]')


def read(*lines):
    return game_log.Reader('unused',clock=lambda:NOW).feed(lines)


PICK=note('New Objective: Pick up 0/8 SCU of Waste from Everus Harbor above Hurston','m1','pickup_0')
DROP=note('New Objective: Deliver 0/8 SCU of Waste to Port Tressler above microTech','m1','dropoff_0')
NEAR=note('New Objective: Deliver 0/16 SCU of Argon to Lorville on Hurston','m2','dropoff_0')
PLACES=[{'name':n,'kind':k,'parent':p,'system':'Stanton'} for n,k,p in
        (('Hurston','planet','Stanton'),('microTech','planet','Stanton'),('Everus Harbor','station','Hurston'),('Port Tressler','station','microTech'),('Lorville','city','Hurston'))]


class Log(unittest.TestCase):
    def test_leg_words(self):
        self.assertEqual(hauling.leg('Deliver 0/168 SCU of Construction Materials to Sakura Sun Goldenrod Workcenter'),
                         {'action':'drop','scu':168,'cargo':'Construction Materials','place':'Sakura Sun Goldenrod Workcenter'})
        self.assertIsNone(hauling.leg('Defeat Hostile Ships'));self.assertIsNone(hauling.leg('Deliver 0/4 SCU of Gold from Lorville'))

    def test_events_carry_the_ids_and_the_whole_leg(self):
        event,=read(note('New Objective: Deliver 0/48 SCU of Pressurized Ice to Covalex Distribution Center S1DC06 above Hurston','abc','dropoff_2'))
        self.assertEqual((event.mission,event.objective),('abc','dropoff_2'));self.assertIn('above Hurston',event.full)

    def test_end_of_a_contract(self):
        event,=read(f'{STAMP}<EndMission> Ending mission for player. MissionId[m1] Player[x] CompletionType[Abandon]')
        self.assertEqual((event.kind,event.mission),('mission-ended','m1'))


class List(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.file=Path(self.tmp.name)/'hauling.json'

    def follow(self,*lines):hauling.follow(read(*lines),self.file,now=NOW)
    def stops(self):return hauling.load(self.file,now=NOW)

    def test_legs_come_and_go(self):
        self.follow(PICK,DROP,NEAR);self.follow(DROP);self.assertEqual(len(self.stops()),3)
        self.follow(note('Objective Complete: Pick up 8/8 SCU of Waste from Everus Harbor above Hurston','m1','pickup_0'))
        self.assertEqual([s['action'] for s in self.stops()],['drop','drop'])
        self.follow(note('Contract Failed: Haul','m1'));self.assertEqual([s['mission'] for s in self.stops()],['m2'])
        self.follow(f'{STAMP}<EndMission> x MissionId[m2] y CompletionType[Complete]');self.assertEqual(self.stops(),[])

    def test_order_picks_up_first_and_keeps_a_planet_together(self):
        self.follow(DROP,NEAR,PICK)
        plan=hauling.order(self.stops(),PLACES)
        self.assertEqual([p.split()[0] for p,_ in plan],['Everus','Lorville','Port'])

    def test_answers(self):
        self.assertIn('no hauling stops',hauling.reply('show my hauling stops',file=self.file,now=NOW))
        self.follow(PICK,DROP)
        out=hauling.reply('what are my hauling stops?',file=self.file,now=NOW)
        self.assertIn('1. Everus Harbor above Hurston: pick up 8 SCU of Waste.',out);self.assertIn('Most on board at once from these pickups: 8 SCU',out)
        self.assertTrue(hauling.reply("what's my next hauling stop",file=self.file,now=NOW).startswith('Next stop, Everus'))
        self.assertIn('not being read',hauling.reply('hauling stops',file=self.file,reading=False,now=NOW))
        hauling.reply('clear my hauling list',file=self.file,now=NOW);self.assertEqual(self.stops(),[])
        self.assertIsNone(hauling.reply('what is hauling',file=self.file))

    def test_old_stops_are_dropped(self):
        self.follow(PICK);self.assertEqual(hauling.load(self.file,now=NOW+hauling.OLD+1),[])


if __name__=='__main__':unittest.main()
