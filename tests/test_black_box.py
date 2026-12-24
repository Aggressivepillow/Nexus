import unittest
from datetime import datetime,timezone

from sc_copilot.black_box import BlackBox,asked
from sc_copilot.copilot_voice import wake_command
from sc_copilot.game_log import Event,Reader

LIT='ANNUNCIATOR_STATE_MAJOR_ON'
BASE={'ship_class':'AEGS_Sabre','hull_pct':100.0,'shield_pct':100.0,'speed_raw':200.0}


def fly(*changes,box=None):
    """A box that saw one good frame and then each change, a quarter second apart."""
    box=box or BlackBox();frame=dict(BASE);box.frame(frame,100.0)
    for i,change in enumerate(changes):
        frame={**frame,**change};box.frame(frame,100.25+i*.25)
    return box


class Asking(unittest.TestCase):
    def test_questions(self):
        for text in ('what just happened','What happened to my ship?','what hit me','was I hit by a missile','was that a torpedo or a collision',
                     'check the black box','Nexus, what the hell just happened','did we crash','why did I blow up'):
            self.assertTrue(asked(text),text);self.assertEqual(wake_command(text),'status',text)

    def test_other_questions_stay_theirs(self):
        for text in ('what happened at the event horizon','what is a torpedo','is there a missile','what happened to Jumptown',
                     'what was that','current status','/black box',None):
            self.assertFalse(asked(text),text)


class Causes(unittest.TestCase):
    def say(self,box,now=102.0,**kw):
        said=box.report(now,**kw);self.assertTrue(said.startswith('Checking your black box data now. '),said);return said

    def test_missile(self):
        said=self.say(fly({'warning_missile':LIT},{'warning_missile':'ANNUNCIATOR_STATE_NOMINAL','shield_pct':20.0,'hull_pct':70.0}))
        self.assertIn('Most likely a missile or torpedo',said);self.assertIn('cannot tell those two apart',said)
        self.assertIn('shields from 100 to 20 percent and hull from 100 to 70 percent',said)

    def test_gunfire(self):
        self.assertIn('Most likely gunfire',self.say(fly({'warning_hit':LIT,'shield_pct':80.0})))

    def test_sudden_stop(self):
        self.assertIn('Most likely a collision: you lost 190',self.say(fly({'speed_raw':10.0,'hull_pct':60.0})))

    def test_unknown_is_said(self):
        said=self.say(fly({'hull_pct':90.0}))
        self.assertIn('Cause unknown',said);self.assertNotIn('Most likely',said)

    def test_log_collision_and_destroyed(self):
        box=fly({'speed_raw':0.0,'hull_pct':0.0})
        box.event(Event('collision','AEGS_Sabre',amount=228),101.0);box.event(Event('ship-lost','AEGS_Sabre',extra='collision'),101.0)
        said=self.say(box,name=lambda c:'Sabre')
        self.assertIn('Your Sabre was destroyed',said);self.assertIn('It was a collision',said);self.assertIn('228 meters',said)

    def test_combat_without_warnings_stays_unknown(self):
        box=BlackBox();box.event(Event('ship-lost','AEGS_Sabre',extra='combat'),100.0)
        said=self.say(box);self.assertIn('lists it as combat',said);self.assertIn('unknown',said)

    def test_shields_switched_off_are_not_damage(self):
        self.assertIn('no damage',self.say(fly({'power_shield_generators':False,'shield_pct':0.0}),values=dict(BASE)))

    def test_quiet_empty_and_expiry(self):
        self.assertIn('nothing recorded',self.say(BlackBox()))
        self.assertIn('missile warning came on',self.say(fly({'warning_missile':LIT})))
        self.assertIn('no damage',self.say(fly({'hull_pct':90.0}),now=800.0,log=True))

    def test_gap_or_new_ship_is_not_damage(self):
        box=fly();box.frame({**BASE,'hull_pct':10.0},200.0);box.frame({**BASE,'ship_class':'MISC_Freelancer','hull_pct':5.0},200.2)
        self.assertEqual(box.entries,[])


class LogLines(unittest.TestCase):
    def test_collision_and_hits_from_the_log(self):
        now=datetime(2026,12,22,2,0,tzinfo=timezone.utc).timestamp();stamp='<2026-12-22T02:00:00.000Z> [Notice] '
        reader=Reader('Game.log',clock=lambda:now)
        found=reader.feed([stamp+'<Expect Incoming Connection> nickname="Pilot_X" playerGEID=123456 [Net]',
            stamp+'<FatalCollision> Fatal Collision occured for vehicle AEGS_Sabre_Raven_200000140754 [Part: body, PlayerPilot: 1] after hitting entity: UNKNOWN. Relative Vel: x: 3.0, y: -4.0, z: 0.0, Collider [Id: -1]',
            stamp+'<Debug Hostility Events> [OnHandleHit] Hit FROM Someone_Else TO ORIG_m80_200000441833. Being sent to child Pilot_X [HitInfo]',
            stamp+'<Debug Hostility Events> [OnHandleHit] Hit FROM PU_Pilots-Gunner_1 TO ORIG_m80_200000441833. Being sent to child Somebody [HitInfo]'])
        self.assertEqual(found,[Event('collision','AEGS_Sabre_Raven',amount=5),Event('ship-hit','ORIG_m80',extra='another attacker')])


if __name__=='__main__':unittest.main()
