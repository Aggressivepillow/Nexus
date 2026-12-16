import unittest
from sc_copilot.manual_awareness import ManualAwareness

class ManualAwarenessTests(unittest.TestCase):
    def test_priority_expiration_and_deduplication(self):
        s=ManualAwareness()
        s.update('shield_pct',20,10)
        s.update('quantum_fuel_pct',9,10)
        s.update('environment_breathable',False,10)
        alerts=s.new_warnings(11)
        self.assertIn('Atmosphere',alerts[0])
        self.assertIn('Quantum fuel',alerts[1])
        self.assertEqual(s.new_warnings(12),())
        self.assertIn('unknown or expired',s.report(131))
        self.assertEqual(s.warnings(131),())
    def test_validation_and_recovery(self):
        s=ManualAwareness()
        for field,value in [('shield_pct',True),('hull_pct',101),('environment_breathable',0),('unknown',5)]:
            with self.assertRaises(ValueError):s.update(field,value,10)
        s.update('hull_pct',30,10)
        self.assertEqual(len(s.new_warnings(10)),1)
        s.update('hull_pct',90,11)
        self.assertEqual(s.new_warnings(11),())
        s.update('hull_pct',30,12)
        self.assertEqual(len(s.new_warnings(12)),1)
        s.clear()
        self.assertEqual(s.warnings(12),())

    def test_voice_readings(self):
        from sc_copilot.manual_awareness import voice_reading,voice_response
        from sc_copilot.game_input_policy import preview,background_allowed
        s=ManualAwareness()
        self.assertEqual(voice_reading('Report quantum fuel 8 percent.'),('quantum_fuel_pct',8))
        self.assertIn('recorded: 8%',voice_response(s,'report quantum fuel 8 percent',10))
        self.assertIn('8%',voice_response(s,'report ship status',11))
        self.assertIsNone(voice_response(s,'report hull 120 percent',11))
        self.assertIn('expired',voice_response(s,'report ship status',131))
        self.assertTrue(background_allowed('report shields 20 percent',(),assisted=False))
        self.assertFalse(background_allowed('report shields 120 percent',(),assisted=False))
        self.assertFalse(background_allowed('report shields 20 percent',('uncertain',),assisted=False))
        self.assertIn('not verified',preview('lower landing gear',{'toggle landing gear':'N'}))
        self.assertIn('SHIFT+N',preview('landing gear toggle',{'toggle landing gear':'SHIFT+N'}))

    def test_repeated_warning_after_expiry_or_recovery_without_intermediate_poll(self):
        s=ManualAwareness();s.update('hull_pct',30,10)
        self.assertEqual(len(s.new_warnings(10)),1)
        s.update('hull_pct',30,131)
        self.assertEqual(len(s.new_warnings(131)),1)
        s.update('hull_pct',90,132);s.update('hull_pct',30,133)
        self.assertEqual(len(s.new_warnings(133)),1)
