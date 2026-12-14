import tempfile
import unittest
from pathlib import Path
from sc_copilot.benchmarks import summarize,retrieval,synthetic
from sc_copilot.core import Knowledge


class BenchmarkTests(unittest.TestCase):
    def test_percentile(self):
        self.assertEqual(summarize(list(range(1,21))),
                         {'samples':20,'median_ms':10.5,'p95_ms':19,'max_ms':20})
        for samples in ([],[float('nan')],[-1]):
            with self.assertRaises(ValueError):summarize(samples)

    def test_bounds(self):
        for rows in (99,50001,True):
            with self.assertRaises(ValueError):synthetic(rows,1)
        for repeats in (0,101,True):
            with self.assertRaises(ValueError):synthetic(100,repeats)

    def test_synthetic_integrity(self):
        result=synthetic(100,3)
        self.assertEqual(result['records'],100)
        self.assertTrue(result['integrity_ok'])
        self.assertEqual(result['unfiltered']['samples'],3)
        self.assertEqual(result['exact_patch_ship']['samples'],3)
        self.assertGreater(result['db_bytes'],0)

    def test_bounded_soak_report(self):
        result=synthetic(100,2,soak_cycles=3)
        self.assertEqual(result['soak']['queries'],12)
        self.assertTrue(result['soak']['integrity_ok'])
        self.assertEqual(result['soak']['cycle_latency']['samples'],3)
        with self.assertRaises(ValueError):synthetic(100,2,soak_cycles=1001)

    def test_local_report_is_read_only_and_private(self):
        with tempfile.TemporaryDirectory() as temp:
            kb=Knowledge(Path(temp)/'private.sqlite')
            kb.remember('private question','private answer')
            with kb.connect() as db:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',
                           ('ships','private name','shield secret','private source','v1'))
            result=retrieval(kb,2)
            self.assertEqual(result['records'],1)
            self.assertNotIn('private',str(result))
            self.assertNotIn(temp,str(result))
            self.assertEqual(kb.history(),[('private question','private answer')])
            with kb.connect() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM records').fetchone()[0],1)
