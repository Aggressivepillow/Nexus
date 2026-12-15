import unittest
from sc_copilot.game_state import compose,GameState,Observation
from sc_copilot.condition_advisor import assess,report

class ConditionAdvisorTests(unittest.TestCase):
    def test_low_hull_before_low_shield(self):
        state=compose(telemetry=('Receiving frames',{'shield_pct':20,'hull_pct':40},100),now=101)
        findings=assess(state)
        self.assertEqual([a.field for a in findings],['hull_pct','shield_pct'])
        self.assertEqual([a.priority for a in findings],[0,1])
        self.assertIn('seeking repair',report(state))
        self.assertIn('combat status',report(state))

    def test_unknown_is_not_readiness(self):
        state=compose(telemetry=('Receiving frames',{'shield_pct':20,'hull_pct':40},95),now=101)
        self.assertTrue(all(a.priority==3 for a in assess(state)))
        self.assertIn('unknown readings are not evidence of readiness',report(state,compact=True))
        self.assertNotIn('seeking repair',report(state))

    def test_unverified_sources_and_invalid_values(self):
        state=GameState((Observation('shield_pct',10,'player declaration',0,'manual'),
                         Observation('hull_pct',float('nan'),'experimental local telemetry',0,'latest')), 'disabled','unknown',None)
        self.assertTrue(all(a.priority==3 for a in assess(state)))
        state=compose(telemetry=('Receiving frames',{'shield_pct':25,'hull_pct':51},100),now=100)
        self.assertEqual([a.priority for a in assess(state)],[1,2])
        self.assertIn('does not establish readiness',report(state))
