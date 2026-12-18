import unittest
from sc_copilot.flight_advice import recommend
from sc_copilot.hud_history import HudHistory
from sc_copilot.manual_awareness import ManualAwareness,DEFAULT_LIMITS
from sc_copilot.ship_voice import parse
from sc_copilot.game_input_policy import background_allowed


class AdviceTests(unittest.TestCase):
    def setUp(self):
        self.s=ManualAwareness()
        self.h=HudHistory()
        for value in (80,60,65,45):
            self.h.record({'quantum_fuel_pct':value})

    def test_history_and_limits(self):
        self.s.update('quantum_fuel_pct',40,0)
        self.assertIn('2 of the last 3',recommend(self.s,self.h,1))
        self.assertNotIn('review pairs',recommend(self.s,HudHistory(),1))
        self.s.set_limits(dict(DEFAULT_LIMITS,quantum_fuel_pct=15))
        self.assertNotIn('review pairs',recommend(self.s,self.h,1))
        self.s.set_limits(DEFAULT_LIMITS)
        self.assertIn('Confirm shield',recommend(self.s,self.h,121))

    def test_gaps(self):
        h=HudHistory()
        for _ in range(4):
            h.record({'quantum_fuel_pct':90})
            h.record({'shield_pct':10})
            h.record({'quantum_fuel_pct':60})
            h.start_session()
            h.record({'quantum_fuel_pct':30})
        self.s.update('quantum_fuel_pct',40,0)
        self.assertNotIn('review pairs',recommend(self.s,h,0))

    def test_priority_no_side_effects(self):
        self.s.update('quantum_fuel_pct',40,0)
        self.s.update('hull_pct',35,0)
        self.assertIn('repair',recommend(self.s,self.h,0))
        self.s.update('environment_breathable',False,0)
        self.assertIn('oxygen',recommend(self.s,self.h,0))
        self.assertEqual(len(self.s.new_warnings(0)),2)

    def test_forecast_and_fallback(self):
        for field in DEFAULT_LIMITS:self.s.update(field,90,0)
        self.assertIn('Recheck hull',recommend(self.s,self.h,0))
        for t in (1,6,11):self.s.update('shield_pct',61-t,t)
        self.assertIn('could reach your 25%',recommend(self.s,self.h,11))

    def test_command(self):
        self.assertEqual(parse('Report flight advice.'),('advice',''))
        self.assertTrue(background_allowed('report flight advice',(),assisted=False))
        self.assertFalse(background_allowed('report flight advice',('uncertain',),assisted=False))
