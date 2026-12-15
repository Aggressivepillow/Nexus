import unittest
from sc_copilot.game_state import compose
from sc_copilot.access_observations import report
from sc_copilot.state_transitions import Tracker

class AccessTests(unittest.TestCase):
    def test_report_does_not_infer_security(self):
        state=compose(telemetry=('Receiving frames',{'door_open_state':'DOOR_OPEN_STATE_OPENED','door_lock_state':'DOOR_LOCK_STATE_LOCKED'},100),now=101)
        result=report(state)
        self.assertIn('reported open',result)
        self.assertIn('reported locked',result)
        self.assertIn('Vehicle lights: unknown',result)
        self.assertIn('do not establish',result)
        self.assertIn('verify door and lock indicators',result)
        self.assertIn('Door indicator: unknown',report(compose(now=105)))

    def test_access_transition_requires_new_frame(self):
        tracker=Tracker()
        def state(stamp,now,lock):
            return compose(telemetry=('Receiving frames',{'ship_class':'Example','door_lock_state':'DOOR_LOCK_STATE_'+lock},stamp),now=now)
        tracker.update(state(1,1,'UNLOCKED'),1)
        tracker.update(state(2,2,'LOCKED'),2)
        self.assertFalse(tracker.update(state(2,3,'LOCKED'),3))
        events=tracker.update(state(4,4,'LOCKED'),4)
        self.assertEqual([(e.field,e.current) for e in events],[('door_lock_state','DOOR_LOCK_STATE_LOCKED')])
