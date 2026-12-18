import unittest
from sc_copilot.trip_fuel import parse_usage, round_trips, forecast
from sc_copilot.trip_learning import learned
from sc_copilot.mission_offers import compare


class FuelTests(unittest.TestCase):
    def setUp(self):
        self.settings = {'Hydrogen':(80,10,1000),'Quantum':(50,10,2000)}
        self.rows = [dict(id=str(i), ship='Test', outcome='Record closed', duration_seconds=120,
                          departed='a', arrived='b', direct_trip=('A','B') if i<3 else ('B','A'),
                          trip_fuel={'Hydrogen':h,'Quantum':q})
                     for i,(h,q) in enumerate([(5,10),(6,11),(99,99),(4,9),(4,9),(4,9)])]

    def test_samples(self):
        self.assertEqual(round_trips(learned(self.rows,'Other')), {})
        self.assertEqual(round_trips(learned(self.rows[:-1],'Test')), {})
        trips = round_trips(learned(self.rows,'Test'))
        self.assertEqual(trips['A','B'], {'Hydrogen':10,'Quantum':20})
        self.rows[0]['trip_fuel']['Hydrogen'] = None
        self.assertEqual(round_trips(learned(self.rows,'Test')), {})
        self.rows[0]['trip_fuel']['Hydrogen'] = 0
        self.assertIn(('A','B'),round_trips(learned(self.rows,'Test')))

    def test_limits(self):
        for bad in ('101','-2','5.1','NaN'):
            with self.assertRaises(ValueError):
                parse_usage(bad)
        self.assertIsNone(parse_usage(''))
        self.assertEqual(parse_usage('0'),0)
        cost,issues,detail = forecast({'Hydrogen':10,'Quantum':20},self.settings)
        self.assertEqual(cost,500)
        self.assertFalse(issues)
        self.assertIn('2 round trips',detail)
        self.assertIn('en-route',forecast({'Hydrogen':91,'Quantum':0},self.settings)[1][0])

    def test_profit_and_reserve(self):
        offer = ('Mining',['2000','100','20','0','0','40','','','0'],'Ready or unnecessary')
        plans = {'A':{'Hydrogen':10,'Quantum':20}, 'B':{'Hydrogen':0,'Quantum':41}}
        report = compare([offer,offer],[],['','0'],plans,self.settings)
        self.assertIn('1,400 aUEC/h',report)
        self.assertIn('Refuel Quantum to at least 51%',report)
        self.assertIn('Offer A is the only feasible',report)
