import unittest
from unittest.mock import Mock,patch
from sc_copilot.diagnostic_session import run
from sc_copilot.model_policy import GIB

MODEL='qwen2.5:3b'
class Fake:
    def __init__(self):self.responses=iter(['42 [1]','UNKNOWN','17 [1]','31 [1]','42 [1]','99 [1]','UNKNOWN'])
    def chat(self,messages):return next(self.responses)

class DiagnosticSessionTests(unittest.TestCase):
    def options(self,**extra):
        return {'inventory':{MODEL:2*GIB},'observe':Mock(return_value={'models':[]}),
                'available':lambda:32*GIB,'snapshot':lambda:[],
                'factory':lambda *_:Fake(),'cleanup':Mock(),**extra}

    def test_seven_synthetic_checks_and_release(self):
        opts=self.options()
        r=run(MODEL,'balanced',**opts)
        self.assertEqual(r['quality']['passed'],4)
        self.assertEqual(r['retrieval']['passed'],3)
        self.assertEqual(r['retrieval']['retained_conversation_rows'],0)
        self.assertTrue(r['cleanup_acknowledged'])
        self.assertTrue(r['idle_after_cleanup'])
        opts['cleanup'].assert_called_once_with(MODEL)

    def test_rejects_resident_server_before_model_call(self):
        opts=self.options(observe=lambda:{'models':[{'name':'existing'}]},factory=Mock())
        with self.assertRaises(ValueError):run(MODEL,'balanced',**opts)
        opts['factory'].assert_not_called()
        opts['cleanup'].assert_not_called()

    def test_rejects_oversize_and_low_headroom(self):
        for overrides in ({'inventory':{MODEL:9*GIB}},{'available':lambda:10*GIB}):
            opts=self.options(factory=Mock(),**overrides)
            with self.assertRaises(ValueError):run(MODEL,'light',**opts)
            opts['factory'].assert_not_called()

    def test_stops_retrieval_on_memory_pressure(self):
        opts=self.options(available=Mock(side_effect=[32*GIB,7*GIB]))
        with patch('sc_copilot.diagnostic_session.evaluate_pipeline',side_effect=AssertionError('must skip')):
            r=run(MODEL,'light',**opts)
        self.assertIsNone(r['retrieval'])
        self.assertIn('headroom',r['stopped'])
        opts['cleanup'].assert_called_once_with(MODEL)

    def test_cleanup_failure_and_nonidle_reported(self):
        opts=self.options(cleanup=Mock(side_effect=OSError()),observe=Mock(side_effect=[
            {'models':[]},{'models':[{'name':MODEL}]},{'models':[{'name':MODEL}]}]))
        r=run(MODEL,'balanced',**opts)
        self.assertFalse(r['cleanup_acknowledged'])
        self.assertFalse(r['idle_after_cleanup'])
        self.assertEqual(r['cleanup_error'],'OSError')
