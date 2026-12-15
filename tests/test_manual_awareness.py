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
