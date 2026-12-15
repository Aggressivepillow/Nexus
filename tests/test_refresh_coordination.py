import io
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request
from unittest.mock import Mock
from sc_copilot.core import Knowledge
from sc_copilot.provider_retry import RetryBudget,RateLimited
from sc_copilot.refresh_coordination import coordinated,path_for,ACTIVE,remaining

class RefreshCoordinationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'db.sqlite')
        self.wiki=Request('https://api.star-citizen.wiki/api/vehicles')
        self.uex=Request('https://api.uexcorp.uk/2.0/commodities_prices')
        self.opener=Mock()
        self.clock=1000
        self.retry=RetryBudget(sleep=Mock(),clock=lambda:self.clock)
    def read(self,request):
        return self.retry.read(self.opener,request,timeout=5,limit=100)
    def limited(self,header):
        self.opener.open.side_effect=HTTPError(self.wiki.full_url,429,'fixture',{'Retry-After':header},io.BytesIO())
        result=coordinated(self.kb,lambda:self.read(self.wiki))
        self.assertIn('deferred',result)
        self.opener.open.side_effect=None
        self.opener.open.return_value=io.BytesIO(b'ok')
    def test_persistent_provider_specific_cooldown(self):
        self.limited('3600')
        self.opener.reset_mock()
        self.assertIn('cooldown active',coordinated(self.kb,lambda:self.read(self.wiki)))
        self.opener.open.assert_not_called()
        self.assertEqual(coordinated(self.kb,lambda:self.read(self.uex)),b'ok')
        self.clock=4600
        self.opener.open.return_value=io.BytesIO(b'ok')
        self.assertEqual(coordinated(self.kb,lambda:self.read(self.wiki)),b'ok')
    def test_invalid_header_uses_conservative_cooldown(self):
        self.limited('invalid')
        with closing(sqlite3.connect(path_for(self.kb))) as db:
            self.assertEqual(remaining(db,'wiki-api',1000),900)
    def test_conflicting_worker_does_not_run(self):
        coordinated(self.kb,lambda:'setup')
        lock=sqlite3.connect(path_for(self.kb))
        try:
            lock.execute('BEGIN IMMEDIATE')
            operation=Mock()
            self.assertIn('coordination lock',coordinated(self.kb,operation))
            operation.assert_not_called()
        finally:
            lock.close()
        self.assertEqual(coordinated(self.kb,lambda:'released'),'released')
    def test_failure_releases_context_and_lock(self):
        def fail():
            self.assertIsNotNone(ACTIVE.get())
            raise ValueError('fixture')
        with self.assertRaises(ValueError):coordinated(self.kb,fail)
        self.assertIsNone(ACTIVE.get())
        self.assertEqual(coordinated(self.kb,lambda:'ok'),'ok')
    def test_cooldown_persists_when_market_catches_error(self):
        self.opener.open.side_effect=HTTPError(self.uex.full_url,429,'fixture',{'Retry-After':'120'},io.BytesIO())
        def caught():
            try:self.read(self.uex)
            except RateLimited:return 'cache retained'
        self.assertEqual(coordinated(self.kb,caught),'cache retained')
        with closing(sqlite3.connect(path_for(self.kb))) as db:
            self.assertEqual(remaining(db,'uex',1000),120)
