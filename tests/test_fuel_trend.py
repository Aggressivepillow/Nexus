import unittest

from sc_copilot.manual_awareness import ManualAwareness, voice_response

H = 'hydrogen_fuel_pct'
Q = 'quantum_fuel_pct'


class FuelTrendTests(unittest.TestCase):
    def series(self, values, field=H, step=30):
        store = ManualAwareness()
        for i, value in enumerate(values):
            store.update(field, value, i*step)
        return store

    def test_rates_and_boundary(self):
        store = self.series([32,31,30])
        for t,v in [(0,80),(30,75),(60,70)]:
            store.update(Q,v,t)
        self.assertEqual(store.estimate(H,60).rate,2)
        self.assertEqual(store.estimate(H,60).minutes_to_low,5)
        self.assertTrue(store.estimate(H,60).approaching)
        self.assertEqual(store.estimate(Q,60).rate,10)
        self.assertIn('Quantum fuel estimated use 10.0',store.report(60))
        self.assertEqual(len(store.new_warnings(60)),2)
        self.assertFalse(store.new_warnings(61))
        self.assertFalse(self.series([33,32,31]).warnings(60))

    def test_insufficient_data(self):
        for values in [[30],[30,25],[80,80,24],[40,26,26],[30,29,28,28]]:
            self.assertIsNone(self.series(values,Q).estimate(Q,100))
        self.assertIsNone(self.series([38,31,24],step=29).estimate(H,58))
        self.assertIsNone(self.series([30,29,28],step=0).estimate(H,0))

    def test_expiry_refill_clear_and_clock_reset(self):
        for stamp,value in [(181,24),(90,75),(90,None),(30,23)]:
            store=self.series([28,27,26])
            self.assertTrue(store.warnings(60))
            self.assertIsNone(store.estimate(H,181))
            self.assertNotIn('estimated use',store.report(181))
            store.update(H,value,stamp)
            self.assertIsNone(store.estimate(H,stamp))
        store=self.series([28,27,26])
        store.clear()
        store.update(H,25,90)
        self.assertIsNone(store.estimate(H,90))

    def test_priority_and_voice(self):
        store=self.series([28,27])
        reply=voice_response(store,'report hydrogen fuel 26 percent',60)
        self.assertEqual(reply.count('Low fuel warning'),1)
        self.assertIn('3.0 min',reply)
        store.update(Q,8,60)
        self.assertEqual([r[2] for r in store.warnings(60)],['critical','forecast'])
        store.update(H,20,90)
        self.assertEqual([r[2] for r in store.warnings(90)],['critical','low'])
        self.assertNotIn('At this pace',store.report(90))

    def test_window_excludes_old_samples(self):
        store=self.series([95,34,33,32,31],step=100)
        self.assertAlmostEqual(store.estimate(H,400).rate,0.6)
