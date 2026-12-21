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
            self.assertEqual(sorted(c[0] for c in calls),sorted(TARGETS))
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
            acquire(kb,discover=lambda:'v1',updater=update,progress=seen.append,workers=1)
            self.assertIn('Contacting',seen[0])
            n=len(TARGETS)
            self.assertIn(f'[1/{n}] ships: downloading… (total 0% complete)',seen)
            self.assertIn(f'[1/{n}] ships: fixture ok (total {round(100/n)}% complete)',seen)
            self.assertIn(f'[3/{n}] missions: failed (ValueError); previous records retained. (total {round(300/n)}% complete)',seen)
            self.assertEqual(sum('downloading' in line for line in seen),len(TARGETS))


class ParallelAcquireTests(unittest.TestCase):
    """Owner request 2026-12-20: download 2-3 categories at once, keep the total % accurate, stop on a rate limit."""
    def kb(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        return Knowledge(Path(folder.name)/'kb.sqlite')

    def test_three_targets_run_at_once_and_report_keeps_target_order(self):
        import threading,time
        lock=threading.Lock();active=[0];peak=[0]
        def update(kb,target,version):
            with lock:active[0]+=1;peak[0]=max(peak[0],active[0])
            time.sleep(.02 if target!='ships' else .08)
            with lock:active[0]-=1
            return 'ok '+target
        seen=[]
        report=acquire(self.kb(),discover=lambda:'v1',updater=update,progress=seen.append)
        self.assertEqual(peak[0],3)
        body=[line.split(': ok')[0] for line in report.splitlines()[1:len(TARGETS)+1]]
        self.assertEqual(body,list(TARGETS))
        self.assertIn(f'Completed {len(TARGETS)}/{len(TARGETS)} targets; 0 failed',report)
        from sc_copilot.knowledge_autoupdate import total_percent
        values=[total_percent(l) for l in seen if total_percent(l) is not None]
        self.assertEqual(values,sorted(values))
        self.assertEqual(values[-1],100)
        self.assertEqual(sum('downloading' in l for l in seen),len(TARGETS))

    def test_rate_limit_stops_new_targets(self):
        from sc_copilot.provider_retry import RateLimited
        started=[]
        def update(kb,target,version):
            started.append(target)
            if target=='ships':raise RateLimited('fixture')
            return 'ok'
        report=acquire(self.kb(),discover=lambda:'v1',updater=update,workers=2)
        self.assertLessEqual(len(started),3)
        self.assertIn('ships: provider rate limit; remaining targets deferred',report)
        self.assertIn('not attempted',report)
        self.assertNotIn(f'Completed {len(TARGETS)}/',report)

    def test_cancel_stops_before_next_target(self):
        import threading
        cancel=threading.Event()
        def update(kb,target,version):
            cancel.set();return 'ok'
        report=acquire(self.kb(),discover=lambda:'v1',updater=update,cancel=cancel,workers=1)
        self.assertIn('ships: ok',report)
        self.assertIn('Stopped before locations',report)
        self.assertIn(f'Completed 1/{len(TARGETS)} targets',report)

    def test_unexpected_database_lock_fails_one_target_only(self):
        import sqlite3
        def update(kb,target,version):
            if target=='missions':raise sqlite3.OperationalError('database is locked')
            return 'ok'
        report=acquire(self.kb(),discover=lambda:'v1',updater=update)
        self.assertIn('missions: failed (OperationalError); previous records retained.',report)
        self.assertIn(f'Completed {len(TARGETS)-1}/{len(TARGETS)} targets; 1 failed',report)

    def test_worker_count_is_bounded(self):
        for bad in (0,5,'3'):
            with self.assertRaises(ValueError):
                acquire(self.kb(),discover=lambda:'v1',updater=lambda *a:'ok',workers=bad)

    def test_parallel_targets_share_coordination_cooldown(self):
        """Workers see the coordinated() lock connection from another thread; a deferral by one stops the rest."""
        from sc_copilot import refresh_coordination as rc
        from sc_copilot.provider_retry import RateLimited
        from urllib.request import Request
        kb=self.kb();request=Request('https://api.star-citizen.wiki/api/items')
        def update(kb,target,version):
            self.assertIsNotNone(rc.ACTIVE.get())
            if target=='ships':rc.defer(request,600,__import__('time').time());raise RateLimited('fixture')
            rc.check(request,__import__('time').time())
            return 'ok'
        report=rc.coordinated(kb,lambda:acquire(kb,discover=lambda:'v1',updater=update,workers=1))
        self.assertIn('ships: provider rate limit',report)
        report=rc.coordinated(kb,lambda:acquire(kb,discover=lambda:'v1',updater=update,targets=('locations','missions')))
        self.assertIn('provider rate limit',report)
        self.assertIn('Completed 0/2 targets',report)


class ParallelSafetyTests(unittest.TestCase):
    def test_item_type_write_holds_apply_lock_and_page_delay_is_shorter(self):
        import inspect
        from sc_copilot import knowledge_sync, wiki_refresh, index_refresh, lore
        from sc_copilot.delta import APPLY_LOCK
        held=[]
        def updater(kb,category,version,exporter):
            held.append(APPLY_LOCK._is_owned());return 'ok'
        rows=[{'type':'Food','uuid':'a'},{'type':'Drink','uuid':'b'}]
        report=knowledge_sync.group_update('kb','food','v1',fetcher=lambda *a,**k:rows,updater=updater)
        self.assertEqual(held,[True,True])
        self.assertIn('items_Food: ok',report)
        from sc_copilot import blueprint_unlocks, ship_ports
        for fn in (wiki_refresh.fetch_vehicles,wiki_refresh.fetch_category,index_refresh.fetch_index,lore.fetch_all,blueprint_unlocks.attach,ship_ports.attach):
            self.assertLessEqual(inspect.signature(fn).parameters['pause'].default,.1)
