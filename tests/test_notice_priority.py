import unittest
from sc_copilot.notice_priority import select_voice
from sc_copilot.condition_events import ConditionEvent

class NoticePriorityTests(unittest.TestCase):
    def test_survival_before_major(self):
        self.assertEqual(select_voice(survival=('air',),engineering=((2,'major'),),fuel=('Fuel (critical).',)), 'air')
        self.assertEqual(select_voice(engineering=((2,'major'),),fuel=('Fuel (critical).',)), 'major')

    def test_critical_fuel_before_condition(self):
        self.assertEqual(select_voice(fuel=('Fuel (critical).',),assessment='condition'), 'Fuel (critical).')
        self.assertEqual(select_voice(fuel=('Fuel (low).',),assessment='condition'), 'condition')

    def test_recovery_quiet(self):
        event=ConditionEvent('Example','hull_pct',50,70,1,'increase')
        self.assertIsNone(select_voice(events=(event,)))
        self.assertEqual(select_voice(engineering=((1,'minor'),),events=(event,)), 'minor')

    def test_adverse_fallback_and_empty(self):
        event=ConditionEvent('Example','hull_pct',70,50,1,'low crossing')
        self.assertEqual(select_voice(events=(event,)),event.describe())
        self.assertIsNone(select_voice())
