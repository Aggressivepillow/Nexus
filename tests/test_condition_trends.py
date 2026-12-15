import unittest
from sc_copilot.condition_trends import Tracker
from sc_copilot.live_telemetry import LiveState

class TrendTests(unittest.TestCase):
    def seed(self,tracker):
        for t,v in ((1,90),(2,85),(3,80)):
            tracker.update({'ship_class':'Example','hull_pct':v,'hydrogen_fuel_pct':v},t)

    def test_projection(self):
        t=Tracker();self.seed(t)
        result=t.report(3)
        self.assertEqual(len(result),2)
        self.assertIn('5.00 percentage points/s',result[0])
        self.assertIn('about 6s',result[0])

    def test_stale_and_recovery(self):
        t=Tracker();self.seed(t)
        self.assertEqual(t.report(7),())
        t.update({'ship_class':'Example','hull_pct':95},4)
        self.assertEqual(t.report(4),())

    def test_missing_and_ship_change(self):
        t=Tracker();self.seed(t)
        t.update({'ship_class':'Example'},4)
        self.assertEqual(t.report(4),())
        self.seed(t)
        t.update({'ship_class':'Other','hull_pct':10},4)
        self.assertEqual(t.report(4),())

    def test_live_state_reset(self):
        s=LiveState();self.seed(s)
        self.assertEqual(len(s.trend_report(3)),2)
        s.clear('Disconnected')
        self.assertEqual(s.trend_report(3),())
