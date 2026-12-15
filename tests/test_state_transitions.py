import unittest
from sc_copilot.game_state import compose,LogState
from sc_copilot.state_transitions import Tracker

def state(now,ship='Example',shield=80,hull=100):
    values={}
    if ship is not None:values['ship_class']=ship
    if shield is not None:values['shield_pct']=shield
    if hull is not None:values['hull_pct']=hull
    return compose(telemetry=('Receiving frames',values,now),now=now)

class TransitionTests(unittest.TestCase):
    def test_debounce_and_single_emission(self):
        tracker=Tracker()
        self.assertFalse(tracker.update(state(1),1))
        self.assertFalse(tracker.update(state(2,shield=20),2))
        self.assertFalse(tracker.update(state(3),3))
        self.assertFalse(tracker.update(state(4,shield=20),4))
        events=tracker.update(state(5,shield=20),5)
        self.assertEqual([(e.field,e.current) for e in events],[('shield_pct','low')])
        self.assertFalse(tracker.update(state(6,shield=20),6))

    def test_identity_and_long_gap_reset(self):
        tracker=Tracker()
        tracker.update(state(1),1)
        tracker.update(state(2,ship='Other',shield=10),2)
        events=tracker.update(state(3,ship='Other',shield=10),3)
        self.assertEqual([(e.field,e.current) for e in events],[('ship_class','Other')])
        self.assertFalse(tracker.update(state(20,ship='Other'),20))
        self.assertFalse(tracker.update(state(19),19))

    def test_loss_is_unknown_not_destruction(self):
        tracker=Tracker()
        tracker.update(state(1),1)
        tracker.update(compose(now=2),2)
        events=tracker.update(compose(now=3),3)
        self.assertIn(('telemetry availability','no recognized fields'),[(e.field,e.current) for e in events])
        self.assertIn(('ship_class','unknown'),[(e.field,e.current) for e in events])
        self.assertTrue(all('destruction' not in e.describe() for e in events))

    def test_log_generation_change_does_not_infer_new_build(self):
        tracker=Tracker()
        def log(now,generation,build):
            return compose(LogState(now,'StarCitizen.exe observed',now,'readable',generation,build,None,None,now),now=now)
        tracker.update(log(1,1,'12345678'),1)
        tracker.update(log(2,2,'87654321'),2)
        self.assertFalse(tracker.update(log(3,2,'87654321'),3))
        tracker.update(log(4,2,'12345678'),4)
        events=tracker.update(log(5,2,'12345678'),5)
        self.assertEqual([(e.field,e.current) for e in events],[('build','12345678')])


    def test_flight_transitions_require_distinct_frames(self):
        tracker=Tracker()
        def flight(received,now,gear,mode,fuel,landed=None):
            values={'ship_class':'Example','landing_gear':'VEHICLE_COMPONENT_DEPLOYMENT_STATE_'+gear,
                    'master_mode':'VEHICLE_MASTER_MODE_'+mode,'hydrogen_fuel_pct':fuel}
            if landed is not None:values['landed']=landed
            return compose(telemetry=('Receiving frames',values,received),now=now)
        tracker.update(flight(1,1,'DEPLOYED','SCM',80,True),1)
        tracker.update(flight(2,2,'RETRACTED','NAVIGATION',19,False),2)
        self.assertFalse(tracker.update(flight(2,3,'RETRACTED','NAVIGATION',19,False),3))
        events=tracker.update(flight(4,4,'RETRACTED','NAVIGATION',19,False),4)
        self.assertEqual({(e.field,e.current) for e in events},{
            ('landing_gear','VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED'),
            ('master_mode','VEHICLE_MASTER_MODE_NAVIGATION'),
            ('hydrogen_fuel_pct','low'),('landed','False')})
        tracker.update(flight(5,5,'RETRACTED','NAVIGATION',19),5)
        events=tracker.update(flight(6,6,'RETRACTED','NAVIGATION',19),6)
        self.assertEqual([(e.field,e.current) for e in events],[('landed','unknown')])

    def test_actor_transitions_without_vehicle(self):
        tracker=Tracker()
        def actor(stamp,now,mode):
            return compose(telemetry=('Receiving frames',{'actor_locomotion':'ACTOR_LOCOMOTION_STATE_'+mode},stamp),now=now)
        self.assertFalse(tracker.update(actor(1,1,'ON_FOOT'),1))
        self.assertFalse(tracker.update(actor(2,2,'EVA'),2))
        self.assertFalse(tracker.update(actor(2,3,'EVA'),3))
        self.assertEqual([(e.field,e.current) for e in tracker.update(actor(4,4,'EVA'),4)],[('actor_locomotion','ACTOR_LOCOMOTION_STATE_EVA')])

    def test_new_ship_class_resets_flight_baseline(self):
        tracker=Tracker()
        def fuel(now,ship,amount):
            return compose(telemetry=('Receiving frames',{'ship_class':ship,'quantum_fuel_pct':amount},now),now=now)
        tracker.update(fuel(1,'Example',80),1)
        tracker.update(fuel(2,'Other',8),2)
        events=tracker.update(fuel(3,'Other',8),3)
        self.assertEqual([(e.field,e.current) for e in events],[('ship_class','Other')])
