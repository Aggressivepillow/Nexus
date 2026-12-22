"""Run the unittest suite and fail on unexpected skips.

Plain ``python -m unittest discover`` passes when Qt or gRPC is missing, because those tests skip.
CI uses this runner so that a broken dependency install cannot silently turn ~50 tests into skips.

    python scripts/run_tests.py                 # same as unittest discover, prints skip reasons
    python scripts/run_tests.py --max-skips 0   # CI: every test must actually run
    python scripts/run_tests.py --shard 2/3     # CI: the second of three equal parts (Windows runs 3 at once)

Sharding deals single tests out in turn (test 1 to shard 1, test 2 to shard 2, ...), sorted by id, so the slow
desktop-window classes are split evenly and every test lands in exactly one shard. --max-skips applies per shard.
Run shards on separate machines, not as parallel processes on one: some tests serve a fake Ollama on its fixed
port 127.0.0.1:11434 and skip as "n/a" when that port is taken.
"""
import argparse
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
NOT_APPLICABLE='n/a on this platform'


def shard_spec(text):
    try: index,count=(int(part) for part in text.split('/'))
    except ValueError: raise argparse.ArgumentTypeError('use INDEX/COUNT, for example 2/3') from None
    if not 1<=index<=count: raise argparse.ArgumentTypeError('INDEX must be from 1 to COUNT')
    return index,count


def flatten(suite):
    for item in suite:
        if isinstance(item,unittest.TestSuite): yield from flatten(item)
        else: yield item


def shard(suite,index,count):
    """The tests of shard index (1-based) of count, dealt out in turn over the tests sorted by id."""
    tests=sorted(flatten(suite),key=lambda test:test.id())
    # A module that fails to import is a test too (unittest's _FailedTest), so it fails whichever shard it lands in.
    return unittest.TestSuite(t for i,t in enumerate(tests) if i%count==index-1)


def release_windows():
    """Delete the desktop windows that finished tests closed. Python and Qt keep a closed window alive, and every new window restyles
    all widgets still alive, so without this each desktop test is slower than the one before (28,000 widgets after 25 windows)."""
    desktop=sys.modules.get('sc_copilot.desktop')
    if desktop is None or not hasattr(desktop,'Window'):return
    from PySide6.QtCore import QCoreApplication,QEvent,QThread
    from PySide6.QtWidgets import QApplication
    if not isinstance(QApplication.instance(),QApplication):return
    for window in QApplication.topLevelWidgets():
        # Deleting a running thread aborts the process, so a window with one is left alone.
        if type(window) is desktop.Window and window.closing and not any(isinstance(v,QThread) and v.isRunning() for v in list(vars(window).values())):
            window.deleteLater();QCoreApplication.sendPostedEvents(window,QEvent.Type.DeferredDelete)


class Result(unittest.TextTestResult):
    def stopTest(self,test):
        super().stopTest(test);release_windows()


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--max-skips',type=int,default=None,help='fail if more tests than this are skipped')
    parser.add_argument('-v','--verbose',action='store_true')
    parser.add_argument('-k',dest='patterns',action='append',default=None,help='only run tests matching this substring')
    parser.add_argument('--shard',type=shard_spec,default=None,metavar='INDEX/COUNT',help='run only this part of the suite')
    args=parser.parse_args(argv)
    # Tests import sibling test modules, and the package must resolve from the repo root.
    for path in (str(ROOT),str(ROOT/'tests')):
        if path not in sys.path: sys.path.insert(0,path)
    loader=unittest.TestLoader()
    if args.patterns: loader.testNamePatterns=[f'*{p}*' for p in args.patterns]
    suite=loader.discover(str(ROOT/'tests'),top_level_dir=str(ROOT/'tests'))
    if args.shard:
        suite=shard(suite,*args.shard)
        print(f'Shard {args.shard[0]}/{args.shard[1]}: {suite.countTestCases()} tests',flush=True)
    result=unittest.TextTestRunner(verbosity=2 if args.verbose else 1,resultclass=Result).run(suite)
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
