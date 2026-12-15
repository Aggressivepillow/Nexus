import unittest
from sc_copilot.wake_training import Trials

class WakeTrainingTests(unittest.TestCase):
    def test_empty(self):
        self.assertIn('No completed',Trials().report())

    def test_positive_and_negative(self):
        t=Trials()
        for expected,detected in ((True,True),(True,False),(True,True),(False,False),(False,True)):
            t.record('hey copilot','quiet',expected,detected)
        self.assertIn('2/3 (66.7%)',t.report())
        self.assertIn('1/2 (50.0%)',t.report())
        self.assertIn('not a false activations-per-hour estimate',t.report())

    def test_changed_conditions_reset(self):
        t=Trials()
        t.record('hey copilot','quiet',True,True)
        t.record('hey copilot','gameplay',False,False)
        self.assertEqual(t.positive,[0,0])
        self.assertEqual(t.negative,[1,0])
        t.record('hello pilot','gameplay',True,False)
        self.assertEqual(t.negative,[0,0])
        self.assertEqual(t.positive,[1,0])
        t.reset()
        self.assertIn('No completed',t.report())

    def test_invalid_trial(self):
        t=Trials()
        for args in [('x','quiet',True,True),('hey copilot','other',True,True),('hey copilot','quiet',1,True)]:
            with self.assertRaises(ValueError):t.record(*args)
        self.assertIsNone(t.phrase)
