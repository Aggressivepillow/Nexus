import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command,split_args
from sc_copilot.scenario_templates import example
from sc_copilot.planner_catalog import ENTRIES

class RecentAdvisorIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.kb=Knowledge(Path(tmp.name)/'db.sqlite')
    def test_examples_registered_and_parseable(self):
        verbs=('/industry-options','/shield-stress','/engineering-faults','/crew-workload','/history-recommend','/operation-decision','/profession-check')
        catalog={e.verb:e for e in ENTRIES}
        for verb in verbs:
            with self.subTest(verb=verb):
                self.assertEqual(catalog[verb].effect,'Local advisor')
                raw=example(verb)
                self.assertIsInstance(json.loads(raw),dict)
                self.assertEqual(split_args(verb,raw),[raw])
    def test_manual_scenario_examples_dispatch(self):
        for verb,expected in [('/industry-options','No feasible confirmed option'),('/engineering-faults','minimal consistent hypotheses'),('/crew-workload','required tasks covered'),('/history-recommend','Qualified historical leads: none'),('/operation-decision','REVIEW REQUIRED'),('/profession-check','UNRESOLVED')]:
            with self.subTest(verb=verb):
                self.assertIn(expected,command(self.kb,verb+' '+example(verb)))
    def test_shield_placeholder_requires_local_data(self):
        self.assertIn('Shield absent or ambiguous',command(self.kb,'/shield-stress '+example('/shield-stress')))
    def test_templates_are_independent(self):
        obj=json.loads(example('/operation-decision'))
        obj['history']['candidates'][0]['confirmed']=True
        self.assertFalse(json.loads(example('/history-recommend'))['candidates'][0]['confirmed'])
