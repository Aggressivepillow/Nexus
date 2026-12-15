import unittest
from sc_copilot.condition_events import Detector
from sc_copilot.live_telemetry import LiveState

def frame(shield=None,hull=None,ship='Example'):
    return {'ship_class':ship,'shield_pct':shield,'hull_pct':hull}

class ConditionTests(unittest.TestCase):
    def test_accumulated_changes_and_crossing(self):
        d=Detector()
        self.assertFalse(d.update(frame(40,90),1))
        self.assertFalse(d.update(frame(35,85),2))
        events=d.update(frame(30,80),3)
        self.assertEqual({e.field for e in events},{'shield_pct','hull_pct'})
        self.assertTrue(all(e.kind=='decrease' for e in events))
        events=d.update(frame(24,80),4)
        self.assertEqual(len(events),1)
        self.assertEqual(events[0].kind,'low crossing')
        self.assertIn('Cause and unique vehicle identity are unknown',events[0].describe())

    def test_discontinuities_and_missing_fields(self):
        d=Detector()
        d.update(frame(100,100),1)
        self.assertFalse(d.update(frame(5,5,'Other'),2))
        self.assertFalse(d.update(frame(100,100,'Other'),10))
        self.assertFalse(d.update(frame(None,100,'Other'),11))
        self.assertFalse(d.update(frame(0,100,'Other'),12))
        self.assertFalse(d.update({},13))
        self.assertFalse(d.update(frame(100,100,'Other'),14))

    def test_stream_pending_events_expire_and_throttle(self):
        s=LiveState(condition_alerts=True)
        s.update(frame(100),1);s.update(frame(80),2)
        self.assertEqual(len(s.drain_condition_events(2.1)),1)
        s.update(frame(60),3)
        self.assertFalse(s.drain_condition_events(3.1))
        s.clear('Reconnect')
        s.update(frame(100),20);s.update(frame(70),21)
        self.assertFalse(s.drain_condition_events(25))
        s.update(frame(60),26);s.update(frame(40),27)
        s.clear('Closed')
        self.assertFalse(s.drain_condition_events(27.1))
        s.update(frame(100),30);s.update(frame(70),31)
        self.assertEqual(len(s.drain_condition_events(31.1)),1)

    def test_disabled_default(self):
        s=LiveState()
        s.update(frame(100),1);s.update(frame(10),2)
        self.assertFalse(s.drain_condition_events(2))
