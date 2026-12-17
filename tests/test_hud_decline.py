import unittest
from sc_copilot.manual_awareness import ManualAwareness, voice_response

SHIELD = 'shield_pct'
HULL = 'hull_pct'


class DeclineTests(unittest.TestCase):
    def seed(self, values=(60,55,50), step=5):
        store=ManualAwareness()
        for i,value in enumerate(values):
            store.update(SHIELD,value,i*step)
        return store

    def test_independent_thresholds_and_deduplication(self):
        s=ManualAwareness()
        for t in (0,5,10):
            s.update(SHIELD,60-t,t)
            s.update(HULL,90-t,t)
        self.assertEqual(s.estimate(SHIELD,10).seconds,25)
        self.assertEqual(s.estimate(HULL,10).seconds,30)
        messages=s.new_warnings(10)
        self.assertEqual(len(messages),2)
        self.assertIn('50% in about 30 seconds',messages[0])
        self.assertIn('25% in about 25 seconds',messages[1])
        self.assertFalse(s.new_warnings(11))
        s.update(SHIELD,65,12)
        self.assertIsNone(s.estimate(SHIELD,12))
        self.assertTrue(s.estimate(HULL,12))

    def test_no_inferred_crossing(self):
        s=self.seed()
        self.assertFalse(s.warnings(35))
        self.assertEqual(s.fresh(35)[SHIELD][0],50)
        self.assertNotIn('could reach',s.report(35))
        s.update(SHIELD,25,36)
        self.assertEqual(s.warnings(36)[0][2],'low')
        self.assertIsNone(s.estimate(SHIELD,36))

    def test_horizon_and_expiry(self):
        s=self.seed((95,90,85))
        self.assertTrue(s.warnings(10))
        self.assertFalse(s.warnings(41))
        self.assertFalse(s.fresh(131))
        s=self.seed((96,91,86))
        self.assertFalse(s.warnings(10))
        self.assertIn('declined',s.report(10))

    def test_reset_and_insufficient_samples(self):
        for values in [(90,40),(90,90,40),(80,70,70),(80,50,60)]:
            self.assertFalse(self.seed(values).warnings(10))
        for step in (0,4,31):
            self.assertIsNone(self.seed(step=step).estimate(SHIELD,2*step))
        for stamp,value in [(41,45),(10,45),(9,45),(15,None),(15,50)]:
            s=self.seed()
            s.update(SHIELD,value,stamp)
            self.assertIsNone(s.estimate(SHIELD,stamp))
        s=self.seed()
        s.clear()
        s.update(SHIELD,40,15)
        self.assertFalse(s.warnings(15))

    def test_voice_and_priority(self):
        s=self.seed((60,55))
        text=voice_response(s,'report shields 50 percent',10)
        self.assertEqual(text.count('could reach'),1)
        s.update(HULL,45,10)
        self.assertEqual([row[2] for row in s.warnings(10)],['low','forecast'])
        self.assertEqual(s.report(10).count('could reach'),1)
