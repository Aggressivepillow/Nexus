"""Run the unittest suite and fail on unexpected skips.

Plain ``python -m unittest discover`` passes when Qt or gRPC is missing, because those tests skip.
CI uses this runner so that a broken dependency install cannot silently turn ~50 tests into skips.

    python scripts/run_tests.py                 # same as unittest discover, prints skip reasons
    python scripts/run_tests.py --max-skips 0   # CI: every test must actually run
"""
import argparse
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
NOT_APPLICABLE='n/a on this platform'


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--max-skips',type=int,default=None,help='fail if more tests than this are skipped')
    parser.add_argument('-v','--verbose',action='store_true')
    parser.add_argument('-k',dest='patterns',action='append',default=None,help='only run tests matching this substring')
    args=parser.parse_args(argv)
    # Tests import sibling test modules, and the package must resolve from the repo root.
    for path in (str(ROOT),str(ROOT/'tests')):
        if path not in sys.path: sys.path.insert(0,path)
    loader=unittest.TestLoader()
    if args.patterns: loader.testNamePatterns=[f'*{p}*' for p in args.patterns]
    suite=loader.discover(str(ROOT/'tests'),top_level_dir=str(ROOT/'tests'))
    result=unittest.TextTestRunner(verbosity=2 if args.verbose else 1).run(suite)
    if result.skipped:
        print(f'\n{len(result.skipped)} skipped test(s):')
        for reason,count in Counter(reason for _,reason in result.skipped).most_common():
            print(f'  {count:4d}  {reason}')
    if not result.wasSuccessful(): return 1
    if result.testsRun==0:
        print('No tests ran.'); return 1
    # Tests for another OS (reason starts with NOT_APPLICABLE) never count; missing dependencies do.
    counted=[r for _,r in result.skipped if not r.startswith(NOT_APPLICABLE)]
    if args.max_skips is not None and len(counted)>args.max_skips:
        print(f'FAILED: {len(counted)} skipped, at most {args.max_skips} allowed. Install the missing dependencies.')
        return 1
    return 0


if __name__=='__main__': raise SystemExit(main())
