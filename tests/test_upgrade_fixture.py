import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
from sc_copilot.upgrade_fixture import seed,verify,checked_root
from sc_copilot.core import Knowledge

class UpgradeFixtureTests(unittest.TestCase):
    def test_preserves_fixture_when_current_schema_opens(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'GITHUB_ACTIONS':'true','RUNNER_TEMP':d}):
            root=Path(d)/'sc-copilot-upgrade-data-fixture'
            seed(root);self.assertTrue(verify(root))
            Knowledge(root/'knowledge.sqlite')
            self.assertTrue(verify(root))
            with closing(sqlite3.connect(root/'knowledge.sqlite')) as db,db:
                db.execute("UPDATE preferences SET value='off' WHERE key='private'")
            with self.assertRaises(ValueError):verify(root)

    def test_requires_ci_and_isolated_path(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'GITHUB_ACTIONS':'false','RUNNER_TEMP':d}):
            root=Path(d)/'sc-copilot-upgrade-data-fixture'
            with self.assertRaises(ValueError):seed(root)
            self.assertFalse(root.exists())
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'GITHUB_ACTIONS':'true','RUNNER_TEMP':d}):
            with self.assertRaises(ValueError):checked_root(d)
            with self.assertRaises(ValueError):checked_root(Path(d)/'player-data')
