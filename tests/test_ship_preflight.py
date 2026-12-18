import unittest
from sc_copilot.ship_preflight import MISSIONS,review
from sc_copilot.ship_voice import parse
from sc_copilot.game_input_policy import background_allowed
from sc_copilot.manual_awareness import ManualAwareness,DEFAULT_LIMITS
from sc_copilot.warning_presets import PRESETS


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.store=ManualAwareness(PRESETS['Mining'])
        for key in DEFAULT_LIMITS:
            self.store.update(key,85,10)
        self.store.update('environment_breathable',True,10)

    def test_missing_expired_and_full(self):
        text=review(self.store,10)
        self.assertIn('Mining preflight',text)
        self.assertIn('above limits',text)
        self.assertIn('50 percentage points above the 35%',text)
        self.store.update('shield_pct',None,11)
        self.assertIn('incomplete',review(self.store,11))
        expired=review(self.store,131)
        self.assertIn('Unknown or expired',expired)
        self.assertNotIn('85%',expired)
        self.assertNotIn('above limits',expired)

    def test_warnings_first(self):
        self.store.update('environment_breathable',False,12)
        self.store.update('quantum_fuel_pct',0,12)
        text=review(self.store,12)
        self.assertIn('oxygen',text)
        self.assertIn('Quantum fuel 0%',text)
        self.assertEqual(len(self.store.new_warnings(12)),2)

    def test_forecast_and_activity_override(self):
        for t in (20,25,30):self.store.update('shield_pct',80-t,t)
        text=review(self.store,30,'Hauling')
        self.assertIn('could reach 35%',text)
        self.assertIn('cargo capacity',text)
        self.assertEqual(self.store.limits,PRESETS['Mining'])

    def test_voice(self):
        self.assertEqual(parse('Run preflight.'),('preflight',''))
        for mission in MISSIONS:
            text='run '+mission+' preflight'
            self.assertEqual(parse(text),('preflight',mission))
            self.assertTrue(background_allowed(text,(),assisted=False))
            self.assertFalse(background_allowed(text,('uncertain',),assisted=False))
        self.assertIsNone(parse('run mining preflight and launch'))
