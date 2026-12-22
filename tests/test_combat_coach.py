import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.combat_coach import AGAIN,BASICS,GAP,GENERAL,OVERVIEW,TIPS,Coach,command,project,reply,switch,topic
from sc_copilot.conversation import kind
from sc_copilot.voice_request import wanted

LIT='ANNUNCIATOR_STATE_MAJOR_ON'

def frame(hit=False,**extra):
    out={'ship_class':'AEGS_Gladius','vehicle_type':'spaceship','landed':False,'shield_pct':80,'hull_pct':100,'speed_raw':180,'ifcs_coupled':True,'decoy_amount':5}
    return {**out,**({'warning_hit':LIT} if hit else {}),**extra}

def fly(coach,frames,start=100.0,step=1.0,quiet=True):
    return [(i,t) for i,f in enumerate(frames) if (t:=coach.update(f,start+i*step,quiet=quiet))]

def long(key):return TIPS[key][0]


class TipTests(unittest.TestCase):
    def test_silent_outside_a_fight_and_on_the_ground(self):
        self.assertEqual(fly(Coach(),[frame(speed_raw=0,ifcs_coupled=False)]*40),[])
        self.assertEqual(fly(Coach(),[frame(True,landed=True)]*40),[])
        self.assertEqual(fly(Coach(),[frame(True,vehicle_type='ground')]*40),[])
        coach=Coach()
        for bad in ({},None,{'ship_class':7}):self.assertIsNone(coach.update(bad,1))

    def test_tip_fits_the_ship_state(self):
        for key,state in (('slow',{'speed_raw':10}),('decoupled',{'ifcs_coupled':False}),('boost',{'boost_critical':True}),
                          ('missile',{'warning_missile':LIT}),('escape',{'shield_pct':0,'hull_pct':50})):
            with self.subTest(key):self.assertEqual(fly(Coach(),[frame(True,**state)]*6)[0][1],long(key))
        self.assertEqual(fly(Coach(),[frame(True)]*20),[])                                        # nothing to correct while being hit
        self.assertEqual(fly(Coach(),[frame(True,warning_missile=LIT,decoy_amount=0)]*8),[])       # no flares left to suggest

    def test_vector_first_then_other_basics_spaced_out(self):
        out=fly(Coach(),[frame(True)]+[frame()]*20+[frame(True)]+[frame()]*20+[frame(True)]+[frame()]*20)
        self.assertEqual([t for _,t in out][:3],[long(k) for k in GENERAL[:3]])
        self.assertTrue(all(b-a>=GAP for (a,_),(b,_) in zip(out,out[1:])))

    def test_term_explained_once_then_a_short_reminder(self):
        out=fly(Coach(),[frame(True,speed_raw=10)]*(AGAIN+10));slow=[(i,t) for i,t in out if t in TIPS['slow']]
        self.assertEqual([t for _,t in slow],list(TIPS['slow']));self.assertGreaterEqual(slow[1][0]-slow[0][0],AGAIN)

    def test_waits_while_someone_talks_without_losing_the_tip(self):
        coach=Coach();self.assertEqual(fly(coach,[frame(True,speed_raw=10)]*6,quiet=False),[])
        self.assertEqual(coach.update(frame(True,speed_raw=10),106,quiet=True),long('slow'))

    def test_one_lesson_after_the_fight(self):
        out=fly(Coach(),[frame(True)]*2+[frame(True,shield_pct=5)]*2+[frame(shield_pct=5)]*70)
        self.assertEqual(sum('Your shields ran out' in t for _,t in out),1);self.assertIn('Your shields ran out',out[-1][1])
        lost=fly(Coach(),[frame(True,shield_pct=5)]*3+[{}]*40)                                     # telemetry gone is not a finished fight
        self.assertFalse(any('ran out' in t for _,t in lost))

    def test_tips_are_short_and_claim_nothing_about_the_enemy(self):
        for first,again in TIPS.values():
            self.assertLessEqual(len(first.split()),32);self.assertLessEqual(len(again.split()),12)
        for text in [t for pair in TIPS.values() for t in pair]+list(BASICS.values())+[OVERVIEW]:
            self.assertNotRegex(text.casefold(),r"the game|he's |target is |enemy is |\u2014|[;|]")


class QuestionTests(unittest.TestCase):
    def test_topics(self):
        for text,key in (("How do I match their vector?",'vector'),('what does matching an enemy vector mean','vector'),('explain jousting','jousting'),
                         ("What's strafing?",'strafe'),('when should I go decoupled','decoupled'),('how do I dodge missiles','missiles'),('how do i use flares','missiles'),
                         ('what is ESP','esp'),('how do I get away in a fight','escape'),('how close should I be in a dogfight','range'),('should I use boost in combat','boost'),
                         ('how should I set power in a fight','power'),('give me combat tips','overview'),('how do I get better at dogfighting','overview'),
                         ('Teach me to dogfight','overview'),('why do I keep dying','overview')):
            with self.subTest(text):
                self.assertEqual(topic(text),key);self.assertTrue(wanted(text));self.assertTrue(reply(text))
        for text in ('match their vector','toggle decoupled mode','what is the range of the Gladius','how do I boost my reputation','how much power does the Gladius use',
                     'what missiles fit the Gladius','how many flares do I have','turn on the shields','',None,'what is '+'x'*300):
            with self.subTest(text):self.assertIsNone(topic(text))

    def test_command_and_switch(self):
        self.assertEqual(command('/dogfight',[]),OVERVIEW);self.assertEqual(command('/dogfight',['Vector']),BASICS['vector']);self.assertIsNone(command('/ship',['x']))
        with self.assertRaises(ValueError):command('/dogfight',['cooking'])
        for text,on in (('Combat coach off',False),('turn on the combat coach',True),('Nexus, turn combat tips off.',False),('stop combat coaching',False)):
            with self.subTest(text):self.assertIs(switch(text),on);self.assertEqual(kind(type('M',(),{'expects':lambda s:False})(),text),'tips')
        self.assertIsNone(switch('turn off the lights'));self.assertIsNone(switch(None))

    def test_routed_before_the_model(self):
        from sc_copilot.core import Knowledge
        from sc_copilot.intelligence import route_question
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'k.sqlite')
            self.assertEqual(route_question(kb,'How do I match their vector?',{}),BASICS['vector'])
            from sc_copilot.gameplay import command as run
            self.assertEqual(run(kb,'/dogfight jousting'),BASICS['jousting'])


@unittest.skipUnless(importlib.util.find_spec('google.protobuf'),'protobuf not installed')
class ProjectionTests(unittest.TestCase):
    def test_flight_settings(self):
        from sc_copilot import official_telemetry as official
        from sc_copilot.live_telemetry import present,project as project_all
        msg=official.response_class()();self.assertEqual(project(msg,present),{})
        flight=msg.vehicle.state.flight.settings;flight.ifcs_coupled.enabled=True;flight.ifcs_esp.active=True
        self.assertEqual(project(msg,present),{'ifcs_coupled':False,'ifcs_esp':True});self.assertIs(project_all(msg)['ifcs_coupled'],False)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopCoachTests(unittest.TestCase):
    def test_independent_switch_and_callouts_first(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d,patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            try:
                self.assertTrue(w.combat_coach.isChecked());w.speak_alerts.setChecked(True);clock=[1000.0]
                def tick(seconds,**state):
                    for _ in range(seconds):
                        clock[0]+=1
                        with patch.object(w.live_state,'snapshot',return_value=('ok',frame(True,**state),True)),patch.object(desktop.time,'monotonic',return_value=clock[0]):w.terrain_tick()
                with patch.object(w,'speak') as speak:
                    w.combat_speaker.add(((2,'Shields 50 percent.'),),clock[0]);tick(1,speed_raw=10)
                    speak.assert_called_once_with('Shields 50 percent.',mood='alert');tick(2,speed_raw=10);speak.assert_called_once()
                    tick(4,speed_raw=10);speak.assert_called_with(long('slow'));self.assertIn('Combat coach: ',w.output.toPlainText())
                    self.assertIn('off',w.tip_command('turn off the combat coach'));self.assertFalse(w.combat_coach.isChecked())
                    self.assertTrue(w.combat_alerts.isChecked());self.assertFalse(desktop.load(w.settings_path)['combat_coach'])
                    calls=speak.call_count;tick(10,speed_raw=10);self.assertEqual(speak.call_count,calls)
                    self.assertIn('on',w.tip_command('combat coach on'));w.combat_alerts.setChecked(False);tick(6,speed_raw=10)
                    speak.assert_called_with(long('slow'))
            finally:w.close()


if __name__=='__main__':unittest.main()
