import importlib.util
import random
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.anticipation import Anticipator, IDLE_AFTER, KINDS, LIFTOFF_QUIET, RESUME, STOP
from sc_copilot.conversation import kind, tip_request
from sc_copilot.reputation import Reputation
from sc_copilot.session_memory import SessionMemory

UP='VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED'
DOWN='VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED'


def engine(level='normal',**kw):
    return Anticipator(level,rng=random.Random(1),**kw)


def air(height,vs,gear=UP,speed=30,**extra):
    return {'landed':False,'altitude_raw':height+600,'radar_altitude_raw':height,'vertical_speed_indicator_raw':vs,'speed_raw':speed,'landing_gear':gear,**extra}


def kinds(tips):
    return [t.kind for t in tips]


class ApproachTests(unittest.TestCase):
    def test_gear_up_callout_once_per_approach(self):
        a=engine()
        self.assertEqual(a.update(air(400,-6),0),[])
        tips=a.update(air(140,-6),1)
        self.assertEqual(kinds(tips),['approach']);self.assertIn('140 meters',tips[0].message);self.assertTrue(tips[0].safety)
        self.assertIn('Say landing gear down',tips[0].message)
        self.assertEqual(a.update(air(120,-6),2),[])
        # Climb out above the re-arm height, come back down: a new approach.
        a.update(air(600,10),3);a.update(air(400,-6),4)
        self.assertEqual(kinds(a.update(air(140,-6),5)),['approach'])

    def test_no_callout_when_climbing_hovering_fast_or_gear_down(self):
        a=engine()
        self.assertEqual(a.update(air(100,6),0),[])                 # climbing
        self.assertEqual(a.update(air(100,0),1),[])                 # hovering
        self.assertEqual(a.update(air(90,-5,speed=220),2),[])       # low pass
        self.assertEqual(a.update(air(80,-5,gear=DOWN,speed=20),3),[])

    def test_sign_guard_uses_reading_trend(self):
        a=engine()
        a.update(air(100,5),0)
        self.assertEqual(a.update(air(120,-5),1),[])   # instrument says descending but radar height went up
        self.assertEqual(kinds(a.update(air(110,-5),2)),['approach'])

    def test_sink_and_fast_approach(self):
        a=engine()
        a.update(air(200,-20,gear=DOWN),0)
        tips=a.update(air(90,-20,gear=DOWN,speed=20),1)
        self.assertEqual(kinds(tips),['sink']);self.assertIn('20 meters a second',tips[0].message);self.assertEqual(tips[0].priority,0)
        tips=a.update(air(50,-5,gear=DOWN,speed=70),2)
        self.assertEqual(kinds(tips),['approach']);self.assertIn('Fast for a landing, 70 meters a second',tips[0].message)
        q=engine('quiet');q.update(air(200,-5,gear=DOWN),0)
        self.assertEqual(q.update(air(50,-5,gear=DOWN,speed=70),1),[])   # speed callout is normal level and up

    def test_needs_planet_altitude_and_quiet_after_liftoff(self):
        a=engine()
        frame=air(100,-5);del frame['altitude_raw']
        self.assertEqual(a.update(frame,0),[])          # radar altitude without a planet altitude: in space
        self.assertEqual(a.update(air(0,-5),1),[])      # zero radar altitude is never trusted
        a=engine()
        a.update({'landed':True},0)
        a.update(air(20,2),1)
        self.assertEqual(a.update(air(30,-3),2),[])     # settling right after takeoff
        a.update(air(40,-3),3)
        self.assertEqual(kinds(a.update(air(30,-3),2+LIFTOFF_QUIET)),['approach'])

    def test_quantum_travel_ignored(self):
        a=engine()
        a.update(air(140,-6,qt_state='traveling'),0)
        self.assertNotIn('approach',kinds(a.update(air(130,-6,qt_state='traveling'),1)))


class IdleTests(unittest.TestCase):
    def frame(self,**extra):
        return {'landed':True,'actor_locomotion':'ACTOR_LOCOMOTION_STATE_SEATED','location_names':('Stanton','Hurston'),**extra}

    def test_one_nudge_then_rearmed_by_activity(self):
        a=engine()
        a.update(self.frame(),0)
        self.assertEqual(a.update(self.frame(),IDLE_AFTER-1),[])
        tips=a.update(self.frame(),IDLE_AFTER)
        self.assertEqual(kinds(tips),['idle']);self.assertIn('Ask me',tips[0].message)
        self.assertEqual(a.update(self.frame(),IDLE_AFTER*3),[])
        a.activity(IDLE_AFTER*3)
        self.assertEqual(kinds(a.update(self.frame(),IDLE_AFTER*4)),['idle'])

    def test_change_or_speech_resets_clock_and_goal_used(self):
        a=engine()
        a.update(self.frame(),0)
        a.update(self.frame(landed=False),IDLE_AFTER-100)
        self.assertEqual(a.update(self.frame(landed=False),IDLE_AFTER+50),[])
        a.activity(IDLE_AFTER+60)
        self.assertEqual(a.update(self.frame(landed=False),IDLE_AFTER*2),[])
        tips=a.update(self.frame(landed=False),IDLE_AFTER*2+60,goal='make 200k hauling')
        self.assertIn('make 200k hauling',tips[0].message)

    def test_moving_is_not_idle_and_quiet_level_never_nudges(self):
        a=engine()
        for t in range(0,IDLE_AFTER*2,60):self.assertEqual(a.update(self.frame(landed=False,speed_raw=200),t),[])
        q=engine('quiet');q.update(self.frame(),0)
        self.assertEqual(q.update(self.frame(),IDLE_AFTER*2),[])


class MuteTests(unittest.TestCase):
    def test_stop_mutes_last_spoken_kind_and_resume(self):
        a=engine()
        a.update(air(400,-6),0)
        tip=a.update(air(140,-6),1)[0]
        a.spoken(tip,1)
        muted,reply=a.mute_last(10)
        self.assertEqual(muted,'approach');self.assertIn('landing approach callouts',reply);self.assertIn('resume tips',reply)
        a.update(air(600,10),11);a.update(air(400,-6),12)
        self.assertEqual(a.update(air(140,-6),13),[])
        a.reset();self.assertEqual(a.muted,{'approach'})
        self.assertIn('back on',a.resume());self.assertEqual(a.muted,set());self.assertEqual(a.resume(),'No tips are muted.')

    def test_nothing_recent_and_shown_fallback(self):
        a=engine()
        self.assertIsNone(a.mute_last(5)[0])
        a.update(air(400,-6),0);tip=a.update(air(140,-6),1)[0]
        a.shown(tip,1)
        self.assertIsNone(a.mute_last(1000)[0])            # too long ago
        self.assertEqual(a.mute_last(30)[0],'approach')

    def test_muted_from_settings_and_validation(self):
        a=engine(muted=['idle','bogus'])
        self.assertEqual(a.muted,{'idle'})
        from sc_copilot.settings import DEFAULTS,validate
        self.assertEqual(DEFAULTS['proactive_muted'],[])
        self.assertEqual(validate({'proactive_muted':['sink','x',3,'idle','sink']})['proactive_muted'],['idle','sink'])
        self.assertEqual(validate({'proactive_muted':'sink'})['proactive_muted'],[])

    def test_phrases(self):
        for text in ('Stop suggesting that','stop that','no more of those','Nexus, stop telling me that.','mute that tip','enough of that'):
            self.assertEqual(tip_request(text),'stop',text)
        for text in ('resume tips','bring back the tips','start suggesting again'):
            self.assertEqual(tip_request(text),'resume',text)
        self.assertEqual(tip_request('forget my reputation'),'forget')
        for text in ('stop','stop quantum','what is my rank','landing gear down'):
            self.assertIsNone(tip_request(text),text)
        self.assertEqual(kind(SessionMemory(),'stop suggesting that'),'tips')
        self.assertTrue(STOP.pattern and RESUME.pattern and 'idle' in KINDS)
        from sc_copilot.copilot_voice import wake_command
        # The wake filter lets it through (desktop runs conversation_command before any action matching).
        self.assertIsNotNone(wake_command('stop suggesting that',memory=SessionMemory()))
        self.assertIsNone(wake_command('stop suggesting that',('low confidence',),memory=SessionMemory()))


class ReputationTipTests(unittest.TestCase):
    def contract(self,done,ident='c1',giver='Covalex Shipping'):
        return {'contract_title':'Deliver boxes','contract_id':ident,'contract_giver':giver,'contract_done':done,'contract_total':2}

    def test_check_in_every_few_contracts(self):
        with tempfile.TemporaryDirectory() as d:
            rep=Reputation(Path(d)/'r.json',today=lambda:'2026-12-20');rep.state('covalex','junior')
            a=engine(reputation=rep)
            out=[]
            for n in range(3):
                ident=f'c{n}'
                a.update(self.contract(0,ident),n*10)
                a.update(self.contract(1,ident),n*10+1)
                out+=a.update(self.contract(2,ident),n*10+2)
            rep_tips=[t for t in out if t.kind=='reputation']
            self.assertEqual(len(rep_tips),1)
            self.assertIn("3 Covalex contracts since you told me you're junior",rep_tips[0].message)
            self.assertEqual(Reputation(Path(d)/'r.json').match('covalex')['done'],3)

    def test_other_giver_and_chatty_new_contract(self):
        with tempfile.TemporaryDirectory() as d:
            rep=Reputation(Path(d)/'r.json');rep.state('covalex','junior')
            a=engine(reputation=rep)
            a.update(self.contract(1,'x',giver='Crusader Security'),0)
            self.assertNotIn('reputation',kinds(a.update(self.contract(2,'x',giver='Crusader Security'),1)))
            self.assertEqual(rep.match('covalex')['done'],0)
            c=engine('chatty',reputation=rep)
            c.update(self.contract(0,'a'),0)
            tips=c.update(self.contract(0,'b'),1)
            self.assertIn('reputation',kinds(tips))
            self.assertIn("You told me you're junior with them",[t for t in tips if t.kind=='reputation'][0].message)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopTipCommandTests(unittest.TestCase):
    """Window methods on a stand-in object, so no extra Window (Windows CI is near its native handle limit)."""
    def test_tip_command_saves_and_ranks_persist(self):
        from sc_copilot import desktop
        from sc_copilot.settings import load,save
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'desktop-settings.json';save(path,{'proactive_level':'chatty'})
            a=engine();rep=Reputation(Path(d)/'r.json')
            private=types.SimpleNamespace(isChecked=lambda:False)
            logged=[]
            w=types.SimpleNamespace(anticipator=a,reputation=rep,settings_path=path,private_conversation=private,
                                    session_memory=SessionMemory(),output=types.SimpleNamespace(appendPlainText=logged.append),
                                    chatter=types.SimpleNamespace(command=lambda text:None))
            w.save_muted_tips=lambda:desktop.Window.save_muted_tips(w)
            self.assertIn('nothing to stop',desktop.Window.tip_command(w,'stop suggesting that'))
            a.update(air(400,-6),0);a.spoken(a.update(air(140,-6),1)[0],1)
            with patch.object(desktop.time,'monotonic',return_value=5):
                self.assertIn('no more landing approach callouts',desktop.Window.tip_command(w,'stop suggesting that'))
            saved=load(path);self.assertEqual(saved['proactive_muted'],['approach']);self.assertEqual(saved['proactive_level'],'chatty')
            self.assertIn('back on',desktop.Window.tip_command(w,'resume tips'));self.assertEqual(load(path)['proactive_muted'],[])
            self.assertIsNone(desktop.Window.tip_command(w,'what is my rank'))
            before=dict(w.session_memory.ranks);w.session_memory.note("I'm junior with Covalex")
            desktop.Window.remember_ranks(w,before)
            self.assertEqual(Reputation(Path(d)/'r.json').match('covalex')['rank'],'junior')
            self.assertIn('junior with covalex',desktop.Window.session_notes(w).casefold())
            self.assertIn('forgotten',desktop.Window.tip_command(w,'forget my reputation'))
            self.assertEqual(Reputation(Path(d)/'r.json').entries,{})


if __name__=='__main__':
    unittest.main()
