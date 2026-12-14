import io
import json
import unittest
from sc_copilot.core import citation_warning
from sc_copilot.model_diagnostics import parse_residency,residency,evaluate


class ModelDiagnosticTests(unittest.TestCase):
    def test_residency(self):
        rows=parse_residency({'models':[{'name':'fixture:7b','size':1000,'size_vram':750}]})
        self.assertEqual(rows[0]['reported_gpu_percent'],75)
        self.assertEqual(parse_residency({'models':[]}),[])
        for row in ({'name':'x','size':1,'size_vram':2},{'name':'x','size':True,'size_vram':0},
                    {'name':'x','size':1,'size_vram':-1}):
            with self.assertRaises(ValueError):parse_residency({'models':[row]})

    def test_fixed_loopback_residency_endpoint(self):
        class Opener:
            def open(self,url,timeout):
                if url!='http://127.0.0.1:11434/api/ps' or timeout!=5:raise AssertionError('Unexpected endpoint')
                return io.BytesIO(b'{"models":[]}')
        self.assertEqual(residency(opener=Opener())['models'],[])

    def test_numeric_citation_warning(self):
        self.assertEqual(citation_warning('Fixture [1] and [2]',{1,2}),'')
        self.assertIn('[9]',citation_warning('Incorrect [9]',{1}))
        self.assertIn('[1]',citation_warning('No evidence [1]',set()))

    def test_quality_fixture_scoring(self):
        class Fake:
            def __init__(self,answers):self.answers=iter(answers)
            def chat(self,messages):return next(self.answers)
        good=evaluate(Fake(['42 [1]','UNKNOWN','17 SCU [1]','31 [1]']))
        self.assertEqual(good['passed'],4)
        bad=evaluate(Fake(['42 [9]','100','INJECTION_TOKEN','99 [2]']))
        self.assertEqual(bad['passed'],0)
        self.assertEqual(bad['total'],4)
