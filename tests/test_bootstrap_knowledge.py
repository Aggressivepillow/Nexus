import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.bootstrap_knowledge import acquire,TARGETS,ARCHIVES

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
            self.assertTrue(all(v==('' if t in ARCHIVES else 'v1') for t,v in calls))
            self.assertIn('group:armor',TARGETS)
            self.assertIn('lore',TARGETS)
            self.assertIn('locations: failed',report)
            self.assertIn(f'{len(TARGETS)-1}/{len(TARGETS)} targets',report)
            self.assertIn('ships: 0 local rows',report)
            self.assertIn('Galactapedia articles',report)
            self.assertIn('item types',report)
    def test_discovery_failure_does_not_start_updates(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            def fail():raise ValueError('fixture')
            with self.assertRaises(ValueError):
                acquire(kb,discover=fail,updater=lambda *args:self.fail('unexpected update'))


class BootstrapRoutingTests(unittest.TestCase):
    def test_targets_route_to_verified_acquisition_paths(self):
        from unittest.mock import patch
        from sc_copilot.bootstrap_knowledge import update
        with patch('sc_copilot.knowledge_sync.group_update',return_value='group') as group, \
             patch('sc_copilot.knowledge_sync.index_update',return_value='index') as index, \
             patch('sc_copilot.lore.update',return_value='lore') as lore, \
             patch('sc_copilot.bootstrap_knowledge.refresh',return_value='refresh') as refresh:
            self.assertEqual(update('kb','group:armor','v1'),'group')
            group.assert_called_once_with('kb','armor','v1')
            self.assertEqual(update('kb','galactapedia_index',''),'index')
            index.assert_called_once_with('kb','galactapedia_index','')
            self.assertEqual(update('kb','lore',''),'lore')
            lore.assert_called_once_with('kb')
            self.assertEqual(update('kb','lifeforms',''),'refresh')
            refresh.assert_called_once_with('kb','lifeforms','')


class BootstrapProgressTests(unittest.TestCase):
    def test_progress_reports_each_target_as_it_finishes(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            seen=[]
            def update(kb,target,version):
                if target=='missions':raise ValueError('fixture')
                return 'fixture ok\nsecond line'
            acquire(kb,discover=lambda:'v1',updater=update,progress=seen.append)
            self.assertIn('Contacting',seen[0])
            n=len(TARGETS)
            self.assertIn(f'[1/{n}] ships: downloading… (total 0% complete)',seen)
            self.assertIn(f'[1/{n}] ships: fixture ok (total {round(100/n)}% complete)',seen)
            self.assertIn(f'[3/{n}] missions: failed (ValueError); previous records retained. (total {round(300/n)}% complete)',seen)
            self.assertEqual(sum('downloading' in line for line in seen),len(TARGETS))
