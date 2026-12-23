import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.combat_coach import AGAIN,BASICS,EXPLAINS,GAP,GENERAL,LESSONS,LESSON_BASICS,NAV,OVERVIEW,PER_FIGHT,TIPS,URGENT_GAP,Coach,command,project,reply,switch,topic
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
                          ('missile',{'warning_missile':LIT}),('escape',{'shield_pct':20}),('nav',{'master_mode':NAV,'shield_pct':0}),
                          ('no_shields',{'power_shield_generators':False,'shield_pct':0}),('no_weapons',{'power_weapons':False,'weapon_entries_reported':2}),
                          ('chaff',{'warning_missile':LIT,'decoy_amount':0,'noise_amount':3}),('no_flares',{'warning_missile':LIT,'decoy_amount':0,'noise_amount':0})):
            with self.subTest(key):self.assertEqual(fly(Coach(),[frame(True,**state)]*6)[0][1],long(key))
        self.assertEqual(fly(Coach(),[frame(True)]*20),[])                                        # nothing to correct while being hit
        self.assertEqual(fly(Coach(),[frame(True,warning_missile=LIT,decoy_amount=0)]*8),[])       # out of flares, chaff unknown

    def test_ships_without_shields_or_guns_are_not_told_to_switch_them_on(self):
        self.assertEqual(fly(Coach(),[frame(True,shield_pct=None,power_shield_generators=False,power_weapons=False)]*10),[])

    def test_basics_spaced_out_few_per_fight_and_different_next_time(self):
        coach=Coach();fight=([frame(True)]+[frame()]*12)*8+[frame()]*70;out=fly(coach,fight)
        self.assertEqual([t for _,t in out if t in [long(k) for k in GENERAL]],[long(k) for k in GENERAL[:PER_FIGHT]])
        self.assertTrue(all(b-a>=GAP for (a,_),(b,_) in zip(out,out[1:])))
        again=fly(coach,fight,start=400);self.assertEqual([t for _,t in again if t in [long(k) for k in GENERAL]],[long(k) for k in GENERAL[PER_FIGHT:2*PER_FIGHT]])

    def test_no_basics_when_the_fight_looks_over(self):
        coach=Coach();out=fly(coach,[frame(True)]*10+[frame()]*4,quiet=False)+fly(coach,[frame()]*14,start=126)   # talked over until it was too late
        self.assertEqual(out,[])

    def test_missile_does_not_wait_for_an_earlier_tip(self):
        out=fly(Coach(),[frame(True,speed_raw=10)]*4+[frame(True,warning_missile=LIT)]*12)
        self.assertEqual([t for _,t in out],[long('slow'),long('missile')]);self.assertEqual(out[1][0]-out[0][0],URGENT_GAP)

    def test_urgent_tip_is_ready_again_in_a_new_fight(self):
        coach=Coach();fly(coach,[frame(True,shield_pct=20)]+[frame(shield_pct=60)]*35)
        self.assertEqual(fly(coach,[frame(True,shield_pct=20)]*2,start=140)[0][1],TIPS['escape'][1])

    def test_nav_never_suggests_flares_guns_or_waiting_for_shields(self):
        out=fly(Coach(),([frame(True,master_mode=NAV,shield_pct=0,warning_missile=LIT,power_weapons=False,power_shield_generators=False,weapon_entries_reported=2)]*3+[frame(master_mode=NAV,shield_pct=0)]*7)*6)
        self.assertEqual({t for _,t in out},set(TIPS['nav']))

    def test_quiet_in_a_turret_and_during_a_jump(self):
        for state in ({'operator_mode':'turret'},{'qt_state':'traveling'}):self.assertEqual(fly(Coach(),[frame(True,speed_raw=10,shield_pct=5,**state)]*20),[])

    def test_habit_reminders_become_rarer(self):
        out=[i for i,t in fly(Coach(),[frame(True,speed_raw=10)]*900) if t in TIPS['slow']]
        self.assertEqual(len(out),3);self.assertGreaterEqual(out[2]-out[1],2*AGAIN)

    def test_boost_is_not_said_twice(self):
        coach=Coach();tick=lambda i,on:coach.update(frame(True,boost_critical=on),100.0+i,watched=True)
        self.assertEqual([t for i in range(5) if (t:=tick(i,True))],[]);tick(5,False)      # the combat watch said the first one
        self.assertEqual(tick(6,True),long('boost'))

    def test_term_explained_once_then_a_short_reminder(self):
        out=fly(Coach(),[frame(True,speed_raw=10)]*(AGAIN+10));slow=[(i,t) for i,t in out if t in TIPS['slow']]
        self.assertEqual([t for _,t in slow],list(TIPS['slow']));self.assertGreaterEqual(slow[1][0]-slow[0][0],AGAIN)

    def test_waits_while_someone_talks_without_losing_the_tip(self):
        coach=Coach();self.assertEqual(fly(coach,[frame(True,speed_raw=10)]*6,quiet=False),[])
        self.assertEqual(coach.update(frame(True,speed_raw=10),106,quiet=True),long('slow'))

    def test_one_lesson_after_the_fight(self):
        coach=Coach();fight=[frame(True)]*2+[frame(True,shield_pct=5)]*2+[frame(shield_pct=5)]*70
        out=fly(coach,fight);self.assertEqual(sum(t in LESSONS['shields'] for _,t in out),1);self.assertEqual(out[-1][1],LESSONS['shields'][0])
        self.assertEqual(fly(coach,fight,start=300)[-1][1],LESSONS['shields'][1])                    # not the same words again
        lost=fly(Coach(),[frame(True,shield_pct=5)]*3+[{}]*40)                                     # telemetry gone is not a finished fight
        self.assertFalse(any('ran out' in t for _,t in lost))

    def test_lesson_fits_the_fight(self):
        def last(frames,**kw):return fly(Coach(),frames+[frame(**kw)]*50)[-1:]
        hurt=[frame(True)]*2+[frame(True,hull_pct=80)]*2
        self.assertEqual(last(hurt,hull_pct=80)[0][1],LESSONS['hull'][0])
        self.assertEqual(last([frame(True)]*2+[frame(True,hull_pct=80,warning_missile=LIT)]*2,hull_pct=80)[0][1],LESSONS['flares'][0])
        self.assertNotIn(last([frame(True)]*2+[frame(True,hull_pct=80,warning_missile=LIT,decoy_amount=4)]*2,hull_pct=80,decoy_amount=4)[0][1],LESSONS['flares'])
        self.assertEqual(last([frame(True)]*2+[frame(True,hull_pct=80,master_mode=NAV,shield_pct=0)]*5,hull_pct=80)[0][1],LESSONS['nav'][0])
        self.assertIn('below 80 percent',last([frame(True)]*25)[0][1])
        self.assertEqual([t for _,t in fly(Coach(),[frame(True)]*2+[frame()]*50) if 'Good flying' in t],[])   # a bump is not a fight

    def test_lesson_after_dying(self):
        for frames,key in (([frame(True,shield_pct=5)]*3,'shields'),([frame(True)]*3,'died')):
            coach=Coach();fly(coach,frames);said=[t for i in range(20) if (t:=coach.update({},104.0+i,dead=True))]
            self.assertEqual(said,[LESSONS[key][0]])
        coach=Coach();fly(coach,[frame(True)]*3);fly(coach,[{}]*30,start=104);self.assertIsNone(coach.update({},140,dead=True))   # left the ship long before

    def test_what_does_that_mean(self):
        coach=Coach();self.assertIsNone(coach.explain('what does that mean?',1))
        fly(coach,[frame(True,speed_raw=10)]*3);self.assertEqual(coach.explain('What does that mean?',110),BASICS['strafe']);self.assertIsNone(coach.explain('what does that mean?',111))
        fly(coach,[frame(True,speed_raw=10)]*400,start=200);self.assertIsNone(coach.explain('how do I do that',9999))
        coach=Coach();fly(coach,[frame(True,speed_raw=10)]*3);self.assertIsNone(coach.explain('where can I refuel',105));self.assertIsNone(coach.explain('explain',106))
        self.assertTrue({EXPLAINS.get(k,k) for k in TIPS}|set(LESSON_BASICS.values())<=set(BASICS))

    def test_tips_are_short_and_claim_nothing_about_the_enemy(self):
        for first,again in TIPS.values():
            self.assertLessEqual(len(first.split()),32);self.assertLessEqual(len(again.split()),12)
        for text in [t for pair in TIPS.values() for t in pair]+list(BASICS.values())+[OVERVIEW]+[t for l in LESSONS.values() for t in l]:
            self.assertLessEqual(len(text.split()),80)
            self.assertNotRegex(text.casefold(),r"the game|he's |target is |enemy is |\u2014|[;|]")


class QuestionTests(unittest.TestCase):
    def test_topics(self):
        for text,key in (("How do I match their vector?",'vector'),('what does matching an enemy vector mean','vector'),('explain jousting','jousting'),
                         ("What's strafing?",'strafe'),('when should I go decoupled','decoupled'),('how do I dodge missiles','missiles'),('how do i use flares','missiles'),
                         ('what is ESP','esp'),('how do I get away in a fight','escape'),('how close should I be in a dogfight','range'),('should I use boost in combat','boost'),
                         ('how should I set power in a fight','power'),('give me combat tips','overview'),('how do I get better at dogfighting','overview'),
                         ('Teach me to dogfight','overview'),('why do I keep dying','overview'),('how do I aim','aim'),('what is a pip','aim'),('why do I keep missing','aim'),('how do I hit them','aim'),
                         ('how do I fight two ships','many'),('which one should I shoot first','many'),('how do I shake him off','chased'),("Someone's on my tail, what do I do?",'chased'),
                         ('what do I do when my shields are down','shields'),('should I be in NAV in a fight','nav'),('Nexus, how do I aim','aim')):
            with self.subTest(text):
                self.assertEqual(topic(text),key);self.assertTrue(wanted(text));self.assertTrue(reply(text))
        for text in ('match their vector','toggle decoupled mode','what is the range of the Gladius','how do I boost my reputation','how much power does the Gladius use',
                     'what missiles fit the Gladius','how do I aim my rifle','how do I aim the mining laser','what did I miss','are my shields down','why are my shields down','he is behind me','someone is following me','how do I fight three people on foot','what is NAV mode','how do I hit the road','how many flares do I have','turn on the shields','',None,'what is '+'x'*300):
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
            self.assertEqual(route_question(kb,"Someone's on my tail, what do I do?",{}),BASICS['chased'])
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
                    clock[0]+=1
                    with patch.object(desktop.time,'monotonic',return_value=clock[0]):self.assertEqual(w.conversation_command('what does that mean?','voice')[0],BASICS['strafe'])
                    self.assertIn('off',w.tip_command('turn off the combat coach'));self.assertFalse(w.combat_coach.isChecked())
                    self.assertTrue(w.combat_alerts.isChecked());self.assertFalse(desktop.load(w.settings_path)['combat_coach'])
                    calls=speak.call_count;tick(10,speed_raw=10);self.assertEqual(speak.call_count,calls)
                    self.assertIn('on',w.tip_command('combat coach on'));w.combat_alerts.setChecked(False);tick(6,speed_raw=10)
                    speak.assert_called_with(long('slow'))
            finally:w.close()


if __name__=='__main__':unittest.main()
