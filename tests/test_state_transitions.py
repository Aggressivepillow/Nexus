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
