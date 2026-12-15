import unittest
from sc_copilot.condition_advisor import event_report
from sc_copilot.condition_events import ConditionEvent
from sc_copilot.live_telemetry import LiveState

class EventAssessmentTests(unittest.TestCase):
    def test_atomic_latest_frame_assessment(self):
        live=LiveState(condition_alerts=True)
        live.update({'ship_class':'Example','shield_pct':80,'hull_pct':90},100)
        live.update({'ship_class':'Example','shield_pct':20,'hull_pct':40},101)
        events,telemetry,now=live.condition_batch(102)
        result=event_report(events,telemetry,now)
        self.assertIn('Hull observation 40%',result)
        self.assertIn('Shield observation 20%',result)
        self.assertLess(result.index('Hull observation'),result.index('Shield observation'))
        self.assertIn('combat status remain unknown',result)
        self.assertFalse(live.condition_batch(102)[0])

    def test_recovery_missing_and_class_change(self):
        event=ConditionEvent('Example','shield_pct',40,20,100,'low crossing')
        for values in ({'ship_class':'Example','shield_pct':35},
                       {'ship_class':'Example'},
                       {'ship_class':'Other','shield_pct':20}):
            self.assertEqual(event_report((event,),('Receiving frames',values,101),102),'')
        self.assertEqual(event_report((event,),('Receiving frames',{'ship_class':'Example','shield_pct':20},100),104),'')

    def test_only_adverse_events_trigger_and_recovery_not_implied(self):
        event=ConditionEvent('Example','hull_pct',40,60,100,'increase')
        self.assertEqual(event_report((event,),('Receiving frames',{'ship_class':'Example','hull_pct':60},101),102),'')
        event=ConditionEvent('Example','hull_pct',90,70,100,'decrease')
        report=event_report((event,),('Receiving frames',{'ship_class':'Example','hull_pct':75},101),102)
        self.assertIn('Hull observation 75%',report)
        self.assertIn('Unavailable: shield_pct',report)
        self.assertNotIn('seeking repair',report)
