"""Questions on foot and the health warning (owner report 2026-12-23)."""
import unittest

from sc_copilot.body_ask import parse,reply
from sc_copilot.copilot_voice import status_answer,wake_command
from sc_copilot.reactions import Reactor
from sc_copilot.situation_brief import brief,with_advice

FOOT={'actor_locomotion':'ACTOR_LOCOMOTION_STATE_ON_FOOT','actor_health_current':64.0,'actor_health_max':100.0,
      'actor_oxygen_current':1.0,'actor_oxygen_max':1.0,'actor_hunger_current':10.0,'actor_hunger_max':100.0,
      'environment_breathable':False,'location_names':('Stanton','Orison')}


class BodyAskTest(unittest.TestCase):
    def test_questions(self):
        for text,topic in (('am I hurt?','injury'),("what's my health",'health'),('how do I fix my left arm','injury'),
                           ('can I take my helmet off','helmet'),('am I hungry','hunger'),("how's my oxygen",'oxygen')):
            self.assertEqual(parse(text),topic,text);self.assertEqual(wake_command(text),'status',text)
        for text in ('how do i heal in this game','what does a medpen do','where is the nearest hospital'):
            self.assertIsNone(parse(text),text)

    def test_answers_from_readings(self):
        self.assertIn('Health 64 percent. Use a medpen',reply('health',FOOT,True))
        self.assertIn('Eat something',reply('hunger',FOOT,True))
        self.assertTrue(reply('helmet',FOOT,True).startswith('No'))
        self.assertIn("isn't reporting your water",reply('thirst',FOOT,True))
        self.assertIn('no live telemetry',reply('health',FOOT,False))

    def test_injuries_come_from_the_log_only(self):
        said=reply('injury',FOOT,True,[('left arm','minor',3,0.0),('left arm','moderate',2,60.0)],180.0)
        self.assertIn('Your left arm has a moderate injury, reported 2 minutes ago',said);self.assertNotIn('minor',said)
        self.assertIn('tier 2 medical bed or better',said);self.assertIn("won't fix",said)
        self.assertIn("hasn't reported an injury",reply('injury',FOOT,True))
        self.assertIn("isn't being read",reply('injury',FOOT,True,log=False))

    def test_on_foot_status_and_brief(self):
        said=status_answer('current status',FOOT,True)
        self.assertIn('On foot',said);self.assertIn('Health 64 percent',said);self.assertNotIn('warning lights',said)
        self.assertIn('health 64 percent',brief(FOOT,True))

    def test_health_warning_once_until_recovered(self):
        reactor=Reactor()
        for now,health in ((1,100.0),(2,40.0),(3,30.0),(4,0.0)):
            reactor.update({**FOOT,'actor_health_current':health,'actor_hunger_current':80.0},now)
        self.assertEqual([r.fact for r in reactor.waiting],['Your health is at 40 percent. Use a medpen if you have one.'])

    def test_the_ai_is_told_what_the_deck_advised(self):
        said=with_advice(brief({'ship_class':'AEGS_Sabre_Raven','shield_pct':22.0,'power_weapons':False},True),
                         [(0.0,'Old.'),(500.0,'Shields 22 percent. Put more power into shields.')],520.0)
        self.assertTrue(said.startswith('You just told them: "Shields 22 percent. Put more power into shields." (20s ago)'))
        self.assertNotIn('Old.',said);self.assertLessEqual(len(said),360)
        self.assertIn('power pips not reported',brief({'power_weapons':False},True))


if __name__=='__main__':unittest.main()
