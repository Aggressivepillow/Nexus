import importlib.util
import argparse
import unittest
from pathlib import Path

SPEC=importlib.util.spec_from_file_location('run_tests_script',Path(__file__).resolve().parents[1]/'scripts'/'run_tests.py')
run_tests=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(run_tests)


def sample_classes():
    # Built here, not at module level, so that discovery does not run them as part of the real suite.
    sample=type('Sample',(unittest.TestCase,),{f'test_{n:02d}':lambda self:None for n in range(10)})
    other=type('Other',(unittest.TestCase,),{'test_a':lambda self:None,'test_b':lambda self:None})
    return sample,other


def ids(suite): return [t.id() for t in run_tests.flatten(suite)]


class ShardTests(unittest.TestCase):
    def suite(self):
        loader=unittest.TestLoader(); sample,other=sample_classes()
        return unittest.TestSuite([loader.loadTestsFromTestCase(other),unittest.TestSuite([loader.loadTestsFromTestCase(sample)])])

    def test_every_test_lands_in_exactly_one_shard(self):
        everything=sorted(ids(self.suite()))
        for count in (1,2,3,5,12,20):
            parts=[ids(run_tests.shard(self.suite(),i,count)) for i in range(1,count+1)]
            self.assertEqual(sorted(sum(parts,[])),everything)
            sizes=[len(p) for p in parts]
            self.assertLessEqual(max(sizes)-min(sizes),1)

    def test_one_class_is_spread_over_shards_and_stays_in_order(self):
        parts=[ids(run_tests.shard(self.suite(),i,3)) for i in (1,2,3)]
        for part in parts:
            self.assertTrue(any('Sample' in t for t in part)); self.assertEqual(part,sorted(part))

    def test_shard_is_stable(self):
        self.assertEqual(ids(run_tests.shard(self.suite(),2,3)),ids(run_tests.shard(self.suite(),2,3)))

    def test_spec_parsing(self):
        self.assertEqual(run_tests.shard_spec('2/3'),(2,3))
        for bad in ('0/3','4/3','3','a/b','1/0','-1/2'):
            with self.assertRaises(argparse.ArgumentTypeError,msg=bad): run_tests.shard_spec(bad)


if __name__=='__main__': unittest.main()
