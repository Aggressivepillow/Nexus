import unittest
from sc_copilot.combat_watch import Tracker,faces,systems_check,Engagement,Life,Speaker,CRITICAL,URGENT,INFO,CALM
from sc_copilot.live_telemetry import LiveState
from sc_copilot.notice_priority import select_voice

def frame(shield=100,hull=100,**extra):
    data={'ship_class':'AEGS_Gladius','shield_pct':shield,'hull_pct':hull}
    for key in ('hit','missile'):
        if key in extra:data['warning_'+key]='ANNUNCIATOR_STATE_'+extra.pop(key)
    data.update(extra);return data

def run(tracker,frames,start=1.0,step=1.0):
    t=start
    for f in frames:tracker.update(f,t);t+=step
    return t-step


class FacesTests(unittest.TestCase):
    def test_layouts(self):
        self.assertEqual(faces([0.5,0.25]),{'shield_front_pct':50.0,'shield_back_pct':25.0})
        self.assertEqual(set(faces([1,1,0.1,0.9])),{'shield_front_pct','shield_back_pct','shield_left_pct','shield_right_pct'})
        self.assertEqual(faces([0.4]),{})            # Bubble shield: overall level already covers it.
        self.assertEqual(faces([0.4,1.5]),{})
        self.assertEqual(faces([0.4,float('nan')]),{})
        self.assertEqual(faces([0.1,0.2,0.3]),{})
        self.assertEqual(faces('xx'),{})


class TrackerTests(unittest.TestCase):
    def test_quiet_flight_starts_nothing(self):
        t=Tracker();end=run(t,[frame() for _ in range(5)])
        self.assertEqual(t.drain(end),());self.assertIsNone(t.current)

    def test_missile_callout_with_countermeasures_and_cooldown(self):
        t=Tracker()
        t.update(frame(missile='MAJOR_FLASHING',decoy_amount=24,noise_amount=12),1)
        notices=t.drain(1)
        self.assertIn((CRITICAL,'Missile warning. 24 flares, 12 chaff reported.'),notices)
        self.assertTrue(any(level==INFO and 'Engagement detected' in m for level,m in notices))
        t.update(frame(missile='NOMINAL',decoy_amount=22,noise_amount=12),2)
        t.update(frame(missile='MAJOR_ON',decoy_amount=20,noise_amount=12),3)   # Within cooldown: counted, not spoken.
        self.assertEqual(t.drain(3),())
        self.assertEqual(t.current.missiles,2)
        t.update(frame(missile='NOMINAL'),4)
        for s in range(5,10):t.update(frame(missile='NOMINAL'),s)
        t.update(frame(missile='MINOR_ON'),12)
        self.assertIn('Countermeasure counts unknown',t.drain(12)[0][1])

    def test_stale_urgent_callout_dropped(self):
        t=Tracker();t.update(frame(missile='MAJOR_ON'),1)
        self.assertTrue(all(level==INFO for level,_ in t.drain(10)))

    def test_shield_drop_starts_engagement(self):
        t=Tracker();run(t,[frame(100),frame(95),frame(85)])
        self.assertIsNotNone(t.current)
        t2=Tracker();run(t2,[frame(100),frame(97),frame(94),frame(91),frame(88)],step=2)   # Slow drain is not combat.
        self.assertIsNone(t2.current)

    def test_shield_face_callout(self):
        t=Tracker()
        t.update(frame(80,hit='MAJOR_ON',shield_front_pct=90,shield_back_pct=85,shield_left_pct=15,shield_right_pct=70),1)
        notices=[m for level,m in t.drain(1) if level==URGENT]
        self.assertEqual(notices,['Left shield 15%, front 90%. Turn your front side toward the threat.'])
        t.update(frame(80,hit='MAJOR_ON',shield_front_pct=90,shield_left_pct=10),2)
        self.assertEqual([m for level,m in t.drain(2) if level==URGENT],[])   # Cooldown.

    def test_face_callout_needs_engagement_and_gap(self):
        t=Tracker();t.update(frame(shield_front_pct=20,shield_back_pct=90),1)
        self.assertEqual(t.drain(1),())
        t.update(frame(hit='MAJOR_ON',shield_front_pct=20,shield_back_pct=50),2)
        self.assertFalse([m for level,m in t.drain(2) if level==URGENT])

    def test_engagement_end_after_action_and_systems_check(self):
        t=Tracker()
        t.update(frame(100,100,hit='MAJOR_ON',decoy_amount=10,noise_amount=4,shield_front_pct=100,shield_back_pct=30),1)
        t.update(frame(40,80,hit='NOMINAL',decoy_amount=2,noise_amount=0,warning_power='ANNUNCIATOR_STATE_MINOR_ON'),2)
        t.update(frame(30,62,hit='MINOR_ON',decoy_amount=2,noise_amount=0),3)
        t.drain(3)
        for s in range(4,4+CALM):t.update(frame(35,62,hit='NOMINAL',decoy_amount=2,noise_amount=0),s)
        self.assertIsNotNone(t.current)
        t.update(frame(35,62,hit='NOMINAL',decoy_amount=2,noise_amount=0,hydrogen_fuel_pct=12,warning_power='ANNUNCIATOR_STATE_MINOR_ON'),4+CALM)
        self.assertIsNone(t.current)
        notices=t.drain(4+CALM)
        spoken=[m for level,m in notices if level==URGENT];text=[m for level,m in notices if level==INFO][0]
        self.assertEqual(spoken,['Engagement over after 3 seconds. Hull 62 percent. Systems check posted.'])
        for part in ('lowest 30%','lost 38 points','2 incoming-hit','8 flares, 4 chaff','back 30%',
                     'Hull 62%: repair before the next fight','Shields 35%','Flares: 2 left','Chaff: 0 left',
                     'Warning lights still on: power','Hydrogen fuel 12%'):
            self.assertIn(part,text)
        self.assertIn('After-action',t.report(40))

    def test_gap_or_ship_change_interrupts(self):
        t=Tracker();t.update(frame(hit='MAJOR_ON'),1)
        t.update(frame(),10)
        self.assertIsNone(t.current);self.assertTrue(t.history[-1].interrupted)
        t.update(frame(hit='MAJOR_ON'),11);t.update({**frame(),'ship_class':'ANVL_Arrow'},12)
        self.assertIsNone(t.current);self.assertEqual(len(t.history),2)
        self.assertIn('telemetry interrupted',t.report(13))

    def test_invalid_inputs_and_out_of_order(self):
        t=Tracker()
        for bad in ({},{'ship_class':'bad name!'},None):t.update(bad,1)
        t.update(frame(hit='MAJOR_ON'),5);t.update(frame(hit='MAJOR_ON'),4)
        self.assertEqual(t.current.hits,1)
        t.update(frame(shield=float('nan'),hull=500,hit='MAJOR_ON'),6)
        self.assertEqual(t.current.min_shield,100)
        self.assertEqual(t.drain(float('inf')),())

    def said(self,frames,step=1.0):
        """Spoken-level callouts frame by frame."""
        t=Tracker();out=[]
        for i,f in enumerate(frames):
            t.update(f,1+i*step);out+=[m for level,m in t.drain(1+i*step) if level>=URGENT]
        return out

    def test_shield_and_hull_steps_speak_once_until_recovered(self):
        hit={'hit':'MAJOR_ON'}
        self.assertEqual(self.said([frame(100),frame(48,**hit),frame(45,**hit),frame(20,**hit),frame(0,**hit),frame(0,90,**hit),frame(0,70,**hit),frame(0,20,**hit)]),
                         ['Shields 48 percent.','Shields 20 percent. Put more power into shields.','Shields down! Break off.','Hull 70 percent.','Hull 20 percent. Get out of there.'])
        self.assertEqual(self.said([frame(100),frame(40,**hit),frame(80,**hit),frame(40,**hit)]).count('Shields 40 percent.'),2)
        self.assertEqual(self.said([frame(30,60),frame(29,59,**hit)]),[])        # already low when we got in
        self.assertEqual(self.said([frame(100),frame(97),frame(94)],2),[])      # no fight

    def test_lights_countermeasures_boost_and_power_advice(self):
        hot={'warning_cooling':'ANNUNCIATOR_STATE_MAJOR_ON'};hit={'hit':'MAJOR_ON'}
        out=self.said([frame(decoy_amount=2,**hit),frame(decoy_amount=0,**hit,**hot),frame(**hit),frame(**hit,**hot),frame(**hit,boost_critical=True),frame(**hit,boost_critical=True)])
        self.assertEqual(out,['Out of flares.','Cooling warning. Ease off the guns.','Boost is spent. More power to engines brings it back faster.'])
        self.assertEqual(self.said([frame(**hot),frame(**hot)]),[])             # outside a fight the light stays on screen only
        steady=self.said([frame(**hit)]*20)
        self.assertEqual(steady,['Shields are holding. You can put more power into weapons.'])

    def test_speaker_spaces_callouts_and_lets_critical_through(self):
        s=Speaker();s.add(((INFO,'text'),(URGENT,'a'),(CRITICAL,'b')),10)
        self.assertEqual(s.next(10,talking=True),'b');self.assertIsNone(s.next(11))
        s.add(((URGENT,'c'),),12);self.assertIsNone(s.next(13));self.assertIsNone(s.next(14,talking=True));self.assertEqual(s.next(14.5),'c')
        s.add(((URGENT,'late'),),20);self.assertIsNone(s.next(30))

    def test_death_and_respawn_lines(self):
        def e(k):return 'GAME_EVENT_TYPE_ACTOR_'+k
        life=Life();life.update((e('LEAVE_SEAT'),e('RESPAWN'),e('SPAWN')),1);self.assertEqual(life.drain(1),())
        life.update((e('DOWNED'),),2);self.assertIn('down',life.drain(2)[0][1])
        life.update((e('DEAD'),e('DEAD')),3);dead=life.drain(3);self.assertEqual(len(dead),1);self.assertEqual(dead[0][0],CRITICAL)
        life.update((e('RESPAWN'),),4);self.assertIn('back',life.drain(4)[0][1])
        life.update((e('DEAD'),),5);self.assertNotEqual(life.drain(5),dead)
        s=LiveState(combat_alerts=True);s.update({},1,events=(e('DEAD'),));self.assertEqual(len(s.drain_combat_notices(1)),1)
        s.set_combat(False);s.update({},2,events=(e('DEAD'),));self.assertEqual(s.drain_combat_notices(2),())

    def test_clean_systems_check(self):
        e=Engagement('X',0,0,100,100,100,100)
        self.assertEqual(systems_check(frame(),e)[1],'- No low readings or warning lights in the latest frame.')


class IntegrationTests(unittest.TestCase):
    def test_live_state_and_voice_priority(self):
        s=LiveState(combat_alerts=True,engineering_alerts=True)
        s.update(frame(missile='MAJOR_ON',decoy_amount=5),1);s.update(frame(missile='MAJOR_ON',decoy_amount=5),2)
        combat=s.drain_combat_notices(2);engineering=s.drain_engineering_notices(2)
        self.assertTrue(engineering)
        self.assertEqual(select_voice(combat=combat,engineering=engineering),'Missile warning. 5 flares reported.')
        self.assertIn('Engagement in progress',s.combat_report(3))
        s.clear('stopped');self.assertIn('telemetry interrupted',s.combat_report(4))

    def test_official_frame_projects_shield_faces(self):
        from sc_copilot import official_telemetry as official
        from sc_copilot.live_telemetry import project
        msg=official.response_class()();msg.vehicle.state.class_name='AEGS_Gladius'
        msg.vehicle.state.shields.level=.6;msg.vehicle.state.shields.faces.extend([1,.5,.25,.75])
        values=project(msg)
        self.assertEqual((values['shield_front_pct'],values['shield_left_pct'],values['shield_right_pct']),(100,25,75))
        msg.vehicle.state.shields.ClearField('faces');msg.vehicle.state.shields.faces.append(.6)
        self.assertNotIn('shield_front_pct',project(msg))

    def test_session_debrief_includes_engagements(self):
        s=LiveState(combat_alerts=True,travel_alerts=True)
        self.assertEqual(s.spoken_debrief(),'')
        s.update(frame(90,80,missile='MAJOR_ON'),1);s.update(frame(85,70,missile='NOMINAL'),2)
        s.clear('stopped')
        text=s.session_debrief()
        self.assertIn('Combat: 1 engagement this session',text);self.assertIn('lowest 70%',text)
        self.assertEqual(s.spoken_debrief(),'Session debrief. 1 engagement. Lowest hull 70 percent. 1 missile warnings.')

    def test_off_by_default(self):
        s=LiveState();s.update(frame(missile='MAJOR_ON'),1)
        self.assertEqual(s.drain_combat_notices(1),());self.assertIn('off for this session',s.combat_report())


if __name__=='__main__':unittest.main()
