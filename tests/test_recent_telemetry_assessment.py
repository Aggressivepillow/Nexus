import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.telemetry_history import History

class RecentAssessmentTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.h=History(Knowledge(Path(tmp.name)/'history.sqlite'))

    def record(self,t,ship='Example',digest='a'*64,**values):
        self.h.record(digest,{'ship_class':ship,**values},received=t)

    def test_empty(self):
        self.assertIn('No recorded',self.h.recent_assessment())

    def test_contiguous_and_coverage(self):
        self.record(10,hull_pct=20)
        self.record(100,hull_pct=90,shield_pct=20)
        self.record(110,hull_pct=40)
        report=self.h.recent_assessment()
        self.assertIn('2 observations | 10s',report)
        self.assertIn('minimum 40%, maximum 90%',report)
        self.assertIn('coverage 1/2',report)
        self.assertIn('Historical opt-in',report)

    def test_descriptor_and_ship_boundary(self):
        self.record(10,hull_pct=10)
        self.record(20,ship='Other',hull_pct=20)
        self.record(30,ship='Other',digest='b'*64,hull_pct=90)
        self.assertIn('1 observations',self.h.recent_assessment())
        self.assertIn('minimum 90%',self.h.recent_assessment())

    def test_unknown_ship(self):
        self.h.record('a'*64,{'hull_pct':90},received=10)
        self.assertIn('ship class unknown',self.h.recent_assessment())
