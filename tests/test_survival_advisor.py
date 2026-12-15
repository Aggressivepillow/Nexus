import unittest
from sc_copilot.game_state import compose
from sc_copilot.survival_advisor import ratio,report
from sc_copilot.live_telemetry import LiveState

class SurvivalTests(unittest.TestCase):
    def test_neutral_gauge_ratios(self):
        state=compose(telemetry=('Receiving frames',{'actor_health_current':40,'actor_health_max':80,'actor_oxygen_current':120,'actor_oxygen_max':100,'actor_hunger_max':100,'environment_breathable':False},100),now=101)
        self.assertEqual(ratio(state,'health'),50)
        self.assertIsNone(ratio(state,'oxygen'))
        self.assertIsNone(ratio(state,'hunger'))
        self.assertIsNone(ratio(state,'unknown'))
        self.assertIn('50.0% of reported maximum',report(state))
        self.assertIn('non-breathable atmosphere',report(state))
        self.assertIn('direction unverified',report(state))
        self.assertIn('duration is unknown',report(state))

    def test_confirmation_and_cooldown(self):
        s=LiveState(survival_alerts=True)
        data={'environment_breathable':False}
        s.update(data,1)
        self.assertFalse(s.drain_survival_notices(1))
        s.update(data,2)
        self.assertIn('non-breathable',s.drain_survival_notices(2)[0])
        s.clear('Reconnect')
        s.update(data,4);s.update(data,5)
        self.assertFalse(s.drain_survival_notices(5))
        s.clear('Reconnect')
        s.update(data,70);s.update(data,71)
        self.assertEqual(len(s.drain_survival_notices(71)),1)

    def test_missing_recovery_and_stale(self):
        s=LiveState(survival_alerts=True)
        data={'environment_breathable':False}
        s.update(data,1);s.update({},2);s.update(data,3)
        self.assertFalse(s.drain_survival_notices(3))
        s.update(data,4);s.update({'environment_breathable':True},5)
        self.assertFalse(s.drain_survival_notices(5))
        s.update(data,6);s.update(data,7)
        self.assertFalse(s.drain_survival_notices(11))
        self.assertIn('does not establish safety',report(compose(telemetry=('Receiving frames',{'environment_breathable':True},100),now=101)))

    def test_default_off(self):
        s=LiveState()
        s.update({'environment_breathable':False},1);s.update({'environment_breathable':False},2)
        self.assertFalse(s.drain_survival_notices(2))
