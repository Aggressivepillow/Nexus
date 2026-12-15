import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.bootstrap_knowledge import acquire,TARGETS

class BootstrapTests(unittest.TestCase):
    def test_empty_database_partial_failure_and_pinned_version(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            calls=[]
            def update(kb,target,version):
                calls.append((target,version))
                if target=='locations':raise ValueError('fixture')
                return 'fixture no changes'
            report=acquire(kb,discover=lambda:'v1',updater=update)
            self.assertEqual([c[0] for c in calls],list(TARGETS))
            self.assertTrue(all(v==('' if t=='lifeforms' else 'v1') for t,v in calls))
            self.assertIn('locations: failed',report)
            self.assertIn('9/10 targets',report)
            self.assertIn('ships: 0 local rows',report)
            self.assertIn('Coverage is partial',report)
    def test_discovery_failure_does_not_start_updates(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            def fail():raise ValueError('fixture')
            with self.assertRaises(ValueError):
                acquire(kb,discover=fail,updater=lambda *args:self.fail('unexpected update'))
