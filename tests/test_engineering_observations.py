import unittest
from sc_copilot.game_state import compose
from sc_copilot.engineering_observations import report

class EngineeringObservationTests(unittest.TestCase):
    def test_prioritized_indicators_and_power(self):
        state=compose(telemetry=('Receiving frames',{'power_engines':True,'power_coolers':False,'warning_cooling':'ANNUNCIATOR_STATE_MAJOR_ON','warning_power':'ANNUNCIATOR_STATE_MINOR_FLASHING'},100),now=101)
        result=report(state)
        self.assertLess(result.index('Cooling: reported major'),result.index('Power: reported minor'))
        self.assertIn('Engines power: reported true',result)
        self.assertIn('Coolers power: reported false',result)
        self.assertIn('Life Support power: unknown',result)
        self.assertIn('do not establish capacity',result)

    def test_stale_indicators_not_reported_as_nominal(self):
        state=compose(telemetry=('Receiving frames',{'warning_power':'ANNUNCIATOR_STATE_MAJOR_ON'},100),now=104)
        result=report(state,compact=True)
        self.assertIn('missing data does not imply nominal',result)
        self.assertIn('recognized indicators: 0/10',result)
        self.assertNotIn('reported major',result)
