import unittest
from sc_copilot.fuel_advisor import report
from sc_copilot.game_state import compose
from sc_copilot.live_telemetry import LiveState

def frame(h=None,q=None,ship='Example'):
    return {'ship_class':ship,'hydrogen_fuel_pct':h,'quantum_fuel_pct':q}

class FuelAdvisorTests(unittest.TestCase):
    def test_fresh_fuel_assessment(self):
        state=compose(telemetry=('Receiving frames',frame(9,18),100),now=101)
        result=report(state)
        self.assertIn('Hydrogen fuel: 9% (critical)',result)
        self.assertIn('Quantum fuel: 18% (low)',result)
        self.assertIn('remaining range',result)
        stale=compose(telemetry=('Receiving frames',frame(9,18),100),now=104)
        self.assertIn('Hydrogen fuel: unknown',report(stale))
        self.assertNotIn('critical',report(stale))

    def test_distinct_confirmation_and_escalation(self):
        s=LiveState(fuel_alerts=True)
        s.update(frame(19,70),1)
        self.assertFalse(s.drain_fuel_notices(1))
        s.update(frame(18,70),2)
        self.assertIn('(low)',s.drain_fuel_notices(2)[0])
        s.update(frame(9,70),3)
        s.update(frame(18,70),4)
        s.update(frame(9,70),5)
        self.assertFalse(s.drain_fuel_notices(5))
        s.update(frame(8,70),6)
        self.assertIn('(critical)',s.drain_fuel_notices(6)[0])
        s.update(frame(8,70),7)
        self.assertFalse(s.drain_fuel_notices(7))

    def test_reconnection_and_expiry(self):
        s=LiveState(fuel_alerts=True)
        s.update(frame(18,70),1);s.update(frame(18,70),2)
        self.assertEqual(len(s.drain_fuel_notices(2)),1)
        s.clear('Reconnecting')
        s.update(frame(18,70),5);s.update(frame(18,70),6)
        self.assertFalse(s.drain_fuel_notices(6))
        s.clear('Reconnecting')
        s.update(frame(18,70),70);s.update(frame(18,70),71)
        self.assertFalse(s.drain_fuel_notices(75))
        s.clear('Reconnecting')
        s.update(frame(18,70),80);s.update(frame(18,70),81)
        s.update(frame(None,70),82)
        self.assertFalse(s.drain_fuel_notices(82))

    def test_opt_in_and_ship_boundary(self):
        s=LiveState()
        s.update(frame(10,10),1);s.update(frame(10,10),2)
        self.assertFalse(s.drain_fuel_notices(2))
        s=LiveState(fuel_alerts=True)
        s.update(frame(10,10),1)
        s.update(frame(10,10,'Other'),2)
        self.assertFalse(s.drain_fuel_notices(2))
        s.update(frame(10,10,'Other'),3)
        self.assertEqual(len(s.drain_fuel_notices(3)),2)
