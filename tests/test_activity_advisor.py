import unittest
from sc_copilot.game_state import compose,LogState
from sc_copilot.gameplay_events import Event
from sc_copilot.activity_advisor import activity,event_advice,compact_context

class ActivityTests(unittest.TestCase):
    def test_current_activity_and_role(self):
        state=compose(telemetry=('Receiving frames',{'actor_locomotion':'ACTOR_LOCOMOTION_STATE_SEATED','actor_crew_role':'ACTOR_CREW_ROLE_PILOT'},100),now=101)
        self.assertIn('Pilot role:',activity(state))
        self.assertIn('Seated:',activity(state))
        eva=compose(telemetry=('Receiving frames',{'actor_locomotion':'ACTOR_LOCOMOTION_STATE_EVA','actor_crew_role':'ACTOR_CREW_ROLE_PILOT','environment_breathable':False},100),now=101)
        self.assertIn('EVA:',activity(eva))
        self.assertIn('current station not established',activity(eva))
        self.assertIn('Atmosphere flag false',activity(eva))
        self.assertNotIn('Pilot role:',activity(eva))
        self.assertIn('Activity unknown',activity(compose(now=105)))

    def test_conditional_receipt_advice(self):
        down=Event('GAME_EVENT_TYPE_ACTOR_DOWNED',100)
        dead=Event('GAME_EVENT_TYPE_ACTOR_DEAD',97)
        future=Event('GAME_EVENT_TYPE_ACTOR_SPAWN',105)
        result=event_advice((down,down,dead,future),101)
        self.assertEqual(len(result),1)
        self.assertIn('identity/current state unknown',result[0])
        self.assertIn('If this concerned your character',result[0])

    def test_compact_context_prioritizes_build_and_activity(self):
        log=LogState(100,'StarCitizen.exe observed',100,'readable',1,'12345678',None,None,None)
        state=compose(log,('Receiving frames',{'ship_class':'Example','shield_pct':75,'actor_locomotion':'ACTOR_LOCOMOTION_STATE_EVA'},100),now=101)
        result=compact_context(state)
        self.assertIn('build ID: 12345678',result)
        self.assertIn('shield_pct: 75',result)
        self.assertIn('EVA:',result)
        self.assertLess(len(result),700)
        self.assertNotIn('EVA:',compact_context(compose(now=105)))

    def test_correlated_guidance_fresh_only(self):
        from sc_copilot.activity_advisor import correlated_guidance
        values={'hull_pct':1,'shield_pct':1,'hydrogen_fuel_pct':5,'actor_locomotion':'ACTOR_LOCOMOTION_STATE_EVA','environment_breathable':False}
        fresh=compose(telemetry=('Receiving frames',values,100),now=101)
        self.assertEqual(len(correlated_guidance(fresh)),3)
        self.assertIn('co-reported',compact_context(fresh))
        self.assertEqual(correlated_guidance(compose(telemetry=('Receiving frames',values,100),now=104)),())

    def test_correlated_guidance_missing_fields(self):
        from sc_copilot.activity_advisor import correlated_guidance
        state=compose(telemetry=('Receiving frames',{'hull_pct':1,'actor_locomotion':'ACTOR_LOCOMOTION_STATE_EVA'},100),now=101)
        self.assertEqual(correlated_guidance(state),())

    def test_role_guidance_pilot_fuel_and_missing_hull(self):
        from sc_copilot.activity_advisor import role_guidance
        values={'actor_locomotion':'ACTOR_LOCOMOTION_STATE_SEATED','actor_crew_role':'ACTOR_CREW_ROLE_PILOT','hydrogen_fuel_pct':5}
        state=compose(telemetry=('Receiving frames',values,100),now=101)
        self.assertEqual(len(role_guidance(state)),2)
        self.assertIn('verify fuel',role_guidance(state)[0])
        self.assertIn('Pilot checklist',compact_context(state))

    def test_role_guidance_gunner_and_crew(self):
        from sc_copilot.activity_advisor import role_guidance
        for role,label in (('GUNNER','Gunner'),('CREW','Crew')):
            values={'actor_locomotion':'ACTOR_LOCOMOTION_STATE_SEATED','actor_crew_role':'ACTOR_CREW_ROLE_'+role,'actor_seat_name':'Station_1'}
            state=compose(telemetry=('Receiving frames',values,100),now=101)
            self.assertIn(label+' checklist',role_guidance(state)[0])
            self.assertIn('Station_1',role_guidance(state)[1])

    def test_role_guidance_stale_or_not_seated(self):
        from sc_copilot.activity_advisor import role_guidance
        values={'actor_locomotion':'ACTOR_LOCOMOTION_STATE_EVA','actor_crew_role':'ACTOR_CREW_ROLE_PILOT','hydrogen_fuel_pct':5}
        self.assertEqual(role_guidance(compose(telemetry=('Receiving frames',values,100),now=101)),())
        values['actor_locomotion']='ACTOR_LOCOMOTION_STATE_SEATED'
        self.assertEqual(role_guidance(compose(telemetry=('Receiving frames',values,100),now=104)),())
