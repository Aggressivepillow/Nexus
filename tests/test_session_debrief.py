import unittest
from sc_copilot.session_debrief import Debrief
from sc_copilot.live_telemetry import LiveState

class SessionDebriefTests(unittest.TestCase):
    def test_empty(self):
        self.assertIn('no accepted frame',Debrief().report())

    def test_coverage(self):
        d=Debrief()
        d.update({'hull_pct':40,'hydrogen_fuel_pct':10},1)
        d.update({'hull_pct':90,'shield_pct':True},2)
        d.update({},3)
        result=d.report()
        self.assertIn('3 accepted frame receipts',result)
        self.assertIn('hull_pct: 2/3 frames with usable values; 1/2',result)
        self.assertIn('shield_pct: no usable values',result)
        self.assertIn('hydrogen_fuel_pct: 1/3 frames with usable values; 1/1',result)

    def test_invalid_or_repeated_stamps(self):
        d=Debrief()
        d.update({},1)
        d.update({'hull_pct':10},1)
        d.update({},float('nan'))
        self.assertIn('1 accepted frame receipts',d.report())
        self.assertIn('hull_pct: no usable values',d.report())

    def test_reconnect_and_new_session(self):
        s=LiveState()
        s.update({'hull_pct':20},1)
        s.clear('Reconnect')
        s.update({'hull_pct':90},5)
        self.assertIn('2 accepted frame receipts',s.session_debrief())
        self.assertIn('no accepted frame',LiveState().session_debrief())

    def test_lesson_candidates_require_repeated_usable_observations(self):
        d=Debrief()
        d.update({'hull_pct':20},1)
        d.update({'hull_pct':30},2)
        self.assertEqual(d.lesson_candidates(),())
        d.update({'hull_pct':80},3)
        candidates=d.lesson_candidates()
        self.assertEqual(len(candidates),1)
        topic,note=candidates[0]
        self.assertEqual(topic,'engineering')
        self.assertIn('2/3 usable frame receipts',note)
        self.assertIn('identity, cause and current condition unknown',note)
        self.assertLessEqual(len(note),500)

    def test_lesson_candidates_multiple_categories_and_reset(self):
        s=LiveState()
        for stamp in (1,2,3):
            s.update({'quantum_fuel_pct':10,'shield_pct':10},stamp)
        self.assertEqual([topic for topic,_ in s.lesson_candidates()],['engineering','navigation'])
        self.assertEqual(LiveState().lesson_candidates(),())

    def test_no_candidates_for_healthy_or_missing_metrics(self):
        d=Debrief()
        for stamp in (1,2,3):
            d.update({'hull_pct':90,'shield_pct':True},stamp)
        self.assertEqual(d.lesson_candidates(),())
