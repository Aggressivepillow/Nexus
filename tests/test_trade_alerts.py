import unittest
from unittest.mock import patch
from sc_copilot.trade_alerts import validate,scan,admit,COOLDOWN

class TradeAlertTests(unittest.TestCase):
    def test_validation_and_profit_threshold(self):
        config=validate('v1',100,10000,100,60,500)
        ranked=[(600,'Gold','A','B',10,'1m','1m'),(499,'Silver','C','D',10,'1m','1m')]
        with patch('sc_copilot.trade_alerts.ranked_candidates',return_value=(ranked,2,0,0,True)) as candidates:
            self.assertEqual(scan(None,config,now=1000),ranked[:1])
            candidates.assert_called_once_with(None,'v1',100,10000,100,60,now=1000)
        for args in [('unknown',100,1000,0,60,1),('v1',0,1000,0,60,1),('v1',100,1000,1001,60,1),('v1',100,1000,0,0,1),('v1',100,1000,0,60,0)]:
            with self.assertRaises(ValueError):validate(*args)

    def test_limit_deduplication_and_cooldown(self):
        rows=[(1000-i,f'Commodity {i}','A','B',10,'1m','1m') for i in range(4)]
        notices,seen=admit(rows,{},100)
        self.assertEqual(len(notices),3)
        notices,seen=admit(rows,seen,101)
        self.assertEqual(len(notices),1)
        self.assertIn('Commodity 3',notices[0])
        notices,seen=admit(rows,seen,102)
        self.assertEqual(notices,[])
        notices,seen=admit(rows,seen,100+COOLDOWN)
        self.assertEqual(len(notices),3)
        self.assertTrue(all('estimated net' in n for n in notices))
