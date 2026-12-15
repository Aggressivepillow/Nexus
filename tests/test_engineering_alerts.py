import unittest
from sc_copilot.live_telemetry import LiveState

def frame(**kwargs):
    return {'ship_class':'Example',**{f'warning_{key}':'ANNUNCIATOR_STATE_'+value for key,value in kwargs.items()}}

class EngineeringAlertTests(unittest.TestCase):
    def test_confirmation_and_escalation(self):
        s=LiveState(engineering_alerts=True)
        s.update(frame(cooling='MINOR_ON'),1)
        self.assertFalse(s.drain_engineering_notices(1))
        s.update(frame(cooling='MINOR_FLASHING'),2)
        self.assertEqual(s.drain_engineering_notices(2)[0][0],1)
        s.update(frame(cooling='MINOR_ON'),3)
        self.assertFalse(s.drain_engineering_notices(3))
        s.update(frame(cooling='MAJOR_ON'),4)
        s.update(frame(cooling='MAJOR_FLASHING'),5)
        notices=s.drain_engineering_notices(5)
        self.assertEqual(notices[0][0],2)
        self.assertIn('major flashing',notices[0][1])

    def test_priority_and_bound(self):
        s=LiveState(engineering_alerts=True)
        data=frame(power='MINOR_ON',cooling='MAJOR_ON',thrusters='MAJOR_ON',shields='MAJOR_ON',radar='MINOR_ON')
        s.update(data,1);s.update(data,2)
        first=s.drain_engineering_notices(2)
        self.assertEqual([level for level,_ in first],[2,2,2])
        self.assertEqual([level for level,_ in s.drain_engineering_notices(3)],[1,1])

    def test_stale_missing_and_reconnect(self):
        s=LiveState(engineering_alerts=True)
        data=frame(power='MAJOR_ON')
        s.update(data,1);s.update(data,2)
        self.assertEqual(len(s.drain_engineering_notices(2)),1)
        s.clear('Reconnect')
        s.update(data,4);s.update(data,5)
        self.assertFalse(s.drain_engineering_notices(5))
        s.clear('Reconnect')
        s.update(data,70);s.update(data,71)
        self.assertFalse(s.drain_engineering_notices(75))
        s.clear('Reconnect')
        s.update(data,80);s.update(data,81)
        s.update(frame(),82)
        self.assertFalse(s.drain_engineering_notices(82))

    def test_default_off_and_ship_change(self):
        s=LiveState()
        s.update(frame(power='MAJOR_ON'),1);s.update(frame(power='MAJOR_ON'),2)
        self.assertFalse(s.drain_engineering_notices(2))
        s=LiveState(engineering_alerts=True)
        s.update(frame(power='MAJOR_ON'),1)
        changed={**frame(power='MAJOR_ON'),'ship_class':'Other'}
        s.update(changed,2)
        self.assertFalse(s.drain_engineering_notices(2))
        s.update(changed,3)
        self.assertEqual(len(s.drain_engineering_notices(3)),1)
