import importlib.util
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.anticipation import Anticipator, GAP, WINDOW, WINDOW_MAX, name, under_fire

NAV='VEHICLE_MASTER_MODE_NAVIGATION'
SCM='VEHICLE_MASTER_MODE_SCM'
GEAR_DOWN='VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED'


def engine(level='normal'):
    return Anticipator(level,rng=random.Random(1))


def travel(eta,**extra):
    return {'ship_class':'RSI_Example','qt_state':'traveling','qt_destination':'Rustville','qt_eta_s':eta,**extra}


class ArrivalTests(unittest.TestCase):
    def test_heads_up_once_per_jump_with_scm_hint(self):
        a=engine()
        self.assertEqual(a.update(travel(120,master_mode=NAV,shield_pct=60),0),[])
        tips=a.update(travel(24,master_mode=NAV,shield_pct=60),1)
        self.assertEqual(len(tips),1)
        tip=tips[0]
        self.assertEqual(tip.kind,'arrival')
        self.assertIn('Rustville',tip.message);self.assertIn('NAV',tip.message);self.assertIn('60 percent',tip.message)
        self.assertIn('Say SCM mode',tip.message)
        self.assertEqual(a.update(travel(20,master_mode=NAV,shield_pct=60),2),[])
        # A new jump gets its own heads-up.
        a.update({'qt_state':'idle'},3)
        a.update(travel(200,master_mode=NAV),4)
        self.assertEqual(len(a.update(travel(22,master_mode=NAV),5)),1)

    def test_skipped_when_already_ready_unless_chatty(self):
        ready=travel(20,master_mode=SCM,shield_pct=100)
        a=engine();a.update(travel(90),0)
        self.assertEqual(a.update(ready,1),[])
        a=engine('chatty');a.update(travel(90),0)
        self.assertEqual(len(a.update(ready,1)),1)

    def test_too_late_or_bad_eta_ignored(self):
        a=engine()
        for eta in (3,float('nan'),-5,'20',None):
            self.assertEqual(a.update(travel(eta,master_mode=NAV),1),[])

    def test_shields_only_hint_in_scm(self):
        a=engine();a.update(travel(90),0)
        tip=a.update(travel(20,master_mode=SCM,shield_pct=40),1)[0]
        self.assertIn('Shields are at 40 percent',tip.message);self.assertNotIn('SCM mode',tip.message)

    def test_expires_before_arrival(self):
        a=engine();a.update(travel(90),0)
        tip=a.update(travel(20,master_mode=NAV),100)[0]
        self.assertLess(tip.expires,120)
        self.assertIs(a.ready(101),tip)
        self.assertIsNone(a.ready(tip.expires))

    def test_gear_down_while_spooling(self):
        a=engine('quiet')
        tips=a.update({'qt_state':'aligning','landing_gear':GEAR_DOWN,'landed':False},0)
        self.assertEqual([t.kind for t in tips],['gear'])
        self.assertEqual(a.update({'qt_state':'aligning','landing_gear':GEAR_DOWN,'landed':False},1),[])
        self.assertEqual(engine().update({'qt_state':'aligning','landing_gear':GEAR_DOWN,'landed':True},0),[])


class ContractTests(unittest.TestCase):
    def frame(self,done,objective='Deliver to Rustville',**extra):
        return {'contract_id':'c1','contract_title':'Red Wind Haul','contract_done':done,'contract_total':2,'contract_objective':objective,**extra}

    def test_first_frame_is_baseline_then_steps(self):
        a=engine()
        self.assertEqual(a.update(self.frame(0,'Pick up at Checkmate'),0),[])
        tip=a.update(self.frame(1),1)[0]
        self.assertIn('1 of 2',tip.message);self.assertIn('Next up: Deliver to Rustville',tip.message)
        self.assertEqual(a.update(self.frame(1),2),[])
        tip=a.update(self.frame(2,None),3)[0]
        self.assertIn('Red Wind Haul',tip.message)

    def test_objective_change_and_new_contract(self):
        a=engine();a.update(self.frame(0,'A'),0)
        self.assertEqual(a.update(self.frame(0,'B'),1)[0].message,'Next up: B.')
        tip=a.update({'contract_id':'c2','contract_title':'Second Job','contract_objective':'Go'},2)[0]
        self.assertEqual(tip.message,'Now tracking Second Job. First up: Go.')

    def test_contract_clock_marks_once(self):
        a=engine()
        base=1_000_000
        tips=a.update(self.frame(0,contract_ends_ms=base+9.6*60000),0,now_ms=base)
        self.assertEqual(len(tips),1);self.assertIn('about 10 minutes left',tips[0].message)
        self.assertEqual(a.update(self.frame(0,contract_ends_ms=base+9*60000),1,now_ms=base),[])
        tips=a.update(self.frame(0,contract_ends_ms=base+2.6*60000),2,now_ms=base)
        self.assertIn('3 minutes',tips[0].message)
        # First seen under 3 minutes: only the 3-minute mark, said once.
        b=engine()
        self.assertEqual(len(b.update(self.frame(0,contract_ends_ms=base+60000),0,now_ms=base)),1)
        self.assertIn('1 minute ',b.pending[0].message)
        self.assertEqual(b.update(self.frame(0,contract_ends_ms=base+30000),1,now_ms=base),[])

    def test_quiet_skips_contract_tips(self):
        a=engine('quiet');a.update(self.frame(0),0)
        self.assertEqual(a.update(self.frame(1),1),[])


class GroundTests(unittest.TestCase):
    def landed(self,qt,**extra):
        return {'landed':True,'armistice_zone':True,'quantum_fuel_pct':qt,**extra}

    def test_refuel_from_learned_rate(self):
        a=engine()
        tip=a.update(self.landed(22,hydrogen_fuel_pct=20),0,rate=2.75)[0]
        self.assertIn('22 percent',tip.message);self.assertIn('about 8 Gm',tip.message);self.assertIn('Hydrogen is at 20',tip.message)
        self.assertFalse(tip.safety)
        self.assertEqual(a.update(self.landed(22),1,rate=2.75),[])
        # Plenty of range at this rate: no tip on the next landing.
        a.update({'landed':False},2)
        self.assertEqual(a.update(self.landed(22),3,rate=0.5),[])

    def test_refuel_without_rate_and_once_per_landing(self):
        a=engine()
        self.assertEqual(a.update(self.landed(40),0),[])
        a.update({'landed':False},1)
        self.assertEqual(len(a.update(self.landed(20),2)),1)
        a.update({'landed':False},3)
        self.assertEqual(len(a.update(self.landed(20),4)),1)

    def test_critical_is_safety_even_when_quiet(self):
        tip=engine('quiet').update(self.landed(5),0)[0]
        self.assertTrue(tip.safety)
        self.assertEqual(engine('quiet').update(self.landed(20),0),[])

    def test_no_refuel_tip_outside_armistice_or_in_flight(self):
        self.assertEqual(engine().update({'landed':True,'armistice_zone':False,'quantum_fuel_pct':5},0),[])
        self.assertEqual(engine().update({'landed':False,'armistice_zone':True,'quantum_fuel_pct':5},0),[])

    def test_departure_check_chatty_only(self):
        seat={'landed':True,'actor_locomotion':'ACTOR_LOCOMOTION_STATE_SEATED','actor_crew_role':'ACTOR_CREW_ROLE_PILOT',
              'hydrogen_fuel_pct':80,'quantum_fuel_pct':64,'contract_title':'Job','contract_objective':'Deliver'}
        self.assertEqual(engine().update(seat,0),[])
        a=engine('chatty')
        tip=a.update(seat,0)[0]
        self.assertEqual(tip.message,'Hydrogen 80, quantum 64, no warning lights. Next up: Deliver.')
        self.assertEqual(a.update(seat,1),[])


class BudgetTests(unittest.TestCase):
    def test_gap_window_and_priority(self):
        a=engine()
        a.update(travel(90),0)
        arrival=a.update(travel(20,master_mode=NAV),1)[0]
        self.assertIs(a.ready(1),arrival)
        a.spoken(arrival,1)
        self.assertIsNone(a.ready(2))
        a.update({'contract_title':'J','contract_done':0,'contract_total':2},GAP-5)
        a.update({'contract_title':'J','contract_done':1,'contract_total':2},GAP-4)
        self.assertIsNone(a.ready(GAP-4))            # Gap since the last spoken tip.
        self.assertIsNotNone(a.ready(1+GAP))
        a.spoken_at=[i for i in range(WINDOW_MAX)]
        a.pending=list(a.pending)
        self.assertIsNone(a.ready(WINDOW_MAX+GAP))
        self.assertIsNone(a.ready(float('inf')))

    def test_safety_skips_gap(self):
        a=engine();a.spoken_at=[0]
        a.update({'landed':True,'armistice_zone':True,'quantum_fuel_pct':3},1)
        self.assertTrue(a.ready(2).safety)

    def test_under_fire_holds_non_safety(self):
        a=engine();a.update(travel(90),0)
        fire={'warning_missile':'ANNUNCIATOR_STATE_MAJOR_FLASHING'}
        self.assertTrue(under_fire(fire));self.assertFalse(under_fire({'warning_hit':'ANNUNCIATOR_STATE_NOMINAL'}))
        self.assertEqual(a.update(travel(20,master_mode=NAV,**fire),1),[])
        a2=engine();a2.update(travel(90),0);a2.update(travel(20,master_mode=NAV),1)
        a2.update(travel(18,master_mode=NAV,**fire),2)
        self.assertEqual(a2.pending,[])

    def test_off_stale_and_reset(self):
        a=engine('off')
        self.assertEqual(a.update(travel(20,master_mode=NAV),1),[])
        a=engine()
        self.assertEqual(a.update({},1),[]);self.assertEqual(a.update(None,1),[]);self.assertEqual(a.update(travel(20),float('nan')),[])
        a.update(travel(90),0);a.update(travel(20,master_mode=NAV),1)
        a.reset()
        self.assertEqual(a.pending,[]);self.assertIsNone(a.ready(2))
        self.assertEqual(Anticipator('bogus').level,'normal')

    def test_names_are_cleaned_and_bounded(self):
        self.assertEqual(name('Rust<ville>\n'),'Rust ville')
        self.assertEqual(len(name('x'*200)),40)
        self.assertIsNone(name(''));self.assertIsNone(name(7))

    def test_never_touches_game_actions(self):
        import inspect, sc_copilot.anticipation as module
        source=inspect.getsource(module)
        for banned in ('game_actions','official_telemetry','trigger(','propose('):
            self.assertNotIn(banned,source)


class GateAndPriorityTests(unittest.TestCase):
    OPTS=dict(enabled=True,visible=True,busy=False,recording=False,transcribing=False,wake=False,conversation=False,speech=False,dialogue=False)

    def test_urgent_cuts_cooldown_after_gap_only(self):
        from sc_copilot.notice_policy import NoticeSpeechGate,URGENT_GAP_SECONDS
        gate=NoticeSpeechGate()
        self.assertTrue(gate.admit(100,**self.OPTS))
        self.assertFalse(gate.admit(101,urgent=True,**self.OPTS))
        self.assertFalse(gate.admit(100+URGENT_GAP_SECONDS+1,**self.OPTS))
        self.assertTrue(gate.admit(100+URGENT_GAP_SECONDS,urgent=True,**self.OPTS))
        self.assertFalse(gate.admit(200,urgent=True,**{**self.OPTS,'speech':True}))
        self.assertFalse(gate.admit(108+URGENT_GAP_SECONDS,urgent=1,**self.OPTS))   # Only a real True counts.

    def test_rank_voice(self):
        from sc_copilot.notice_priority import rank_voice,select_voice,URGENT
        self.assertEqual(rank_voice(survival=('air',)),(0,'air'))
        self.assertLessEqual(rank_voice(combat=((2,'Missile'),))[0],URGENT)
        self.assertGreater(rank_voice(assessment='condition')[0],URGENT)
        self.assertIsNone(rank_voice());self.assertIsNone(select_voice())

    def test_settings_level(self):
        from sc_copilot.settings import DEFAULTS,validate
        self.assertEqual(DEFAULTS['proactive_level'],'normal')
        self.assertEqual(validate({'proactive_level':'chatty'})['proactive_level'],'chatty')
        self.assertEqual(validate({'proactive_level':'loud'})['proactive_level'],'normal')


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopProactiveTests(unittest.TestCase):
    def test_setting_and_tick(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            self.assertEqual(w.proactive_level.currentData(),'normal')
            w.proactive_level.setCurrentIndex(w.proactive_level.findData('quiet'))
            self.assertEqual(w.anticipator.level,'quiet')
            w.proactive_level.setCurrentIndex(w.proactive_level.findData('normal'))
            frames=iter([travel(90,master_mode=NAV),travel(20,master_mode=NAV)])
            spoken=[]
            with patch.object(w.live_state,'snapshot',side_effect=lambda *a:('ok',next(frames),True)), \
                 patch.object(w,'can_speak_notice',return_value=True),patch.object(w,'speak',side_effect=spoken.append):
                w.proactive_tick();w.proactive_tick()
            self.assertEqual(len(spoken),1);self.assertIn('Rustville',spoken[0])
            self.assertIn('Co-pilot tip:',w.output.toPlainText())
            # Pending action confirmation: no tip is spoken over it.
            w.anticipator.reset();w.anticipator.spoken_at=[]
            frames=iter([travel(90,master_mode=NAV),travel(20,master_mode=NAV)])
            w.action_gate.pending=object();spoken.clear()
            with patch.object(w.live_state,'snapshot',side_effect=lambda *a:('ok',next(frames),True)), \
                 patch.object(w,'can_speak_notice',return_value=True),patch.object(w,'speak',side_effect=spoken.append):
                w.proactive_tick();w.proactive_tick()
            self.assertEqual(spoken,[])
            w.action_gate.pending=None
            w.close();app.processEvents()


if __name__=='__main__':
    unittest.main()
