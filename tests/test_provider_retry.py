import io
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError,URLError
from unittest.mock import Mock
from sc_copilot.core import Knowledge
from sc_copilot.provider_retry import RetryBudget,RateLimited,delay
from sc_copilot.market_schedule import refresh

def http(code,after=None):
    return HTTPError('https://example.invalid',code,'fixture',{} if after is None else {'Retry-After':after},io.BytesIO())

class ProviderRetryTests(unittest.TestCase):
    def setUp(self):
        self.sleep=Mock();self.retry=RetryBudget(sleep=self.sleep,clock=lambda:0)
        self.opener=Mock()
    def read(self):
        return self.retry.read(self.opener,'fixture',timeout=5,limit=10)
    def test_transient_http_and_timeout(self):
        self.opener.open.side_effect=[http(503,'3'),URLError(TimeoutError()),io.BytesIO(b'ok')]
        self.assertEqual(self.read(),b'ok')
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list],[3,2])
        self.assertEqual(self.retry.remaining,1)
    def test_rate_limit_deferral(self):
        self.opener.open.side_effect=http(429,'120')
        with self.assertRaises(RateLimited):self.read()
        self.sleep.assert_not_called()
        self.assertEqual(self.opener.open.call_count,1)
        self.assertEqual(delay('Thu, 01 Jan 1970 00:00:10 GMT',1,0),10)
    def test_permanent_error_and_size_no_retry(self):
        for failure in (http(403),URLError('certificate failure')):
            self.opener.reset_mock();self.opener.open.side_effect=failure
            with self.assertRaises(OSError):self.read()
            self.assertEqual(self.opener.open.call_count,1)
        self.opener.open.side_effect=None;self.opener.open.return_value=io.BytesIO(b'x'*11)
        with self.assertRaises(ValueError):self.read()
        self.sleep.assert_not_called()
    def test_budget_shared_between_requests(self):
        self.opener.open.side_effect=[http(502),http(503),io.BytesIO(b'ok'),http(504),io.BytesIO(b'ok'),http(503)]
        self.assertEqual(self.read(),b'ok')
        self.assertEqual(self.read(),b'ok')
        with self.assertRaises(HTTPError):self.read()
        self.assertEqual(self.retry.remaining,0)
        self.assertEqual(self.sleep.call_count,3)
    def test_market_rate_limit_stops_remaining_requests(self):
        with tempfile.TemporaryDirectory() as temp:
            kb=Knowledge(Path(temp)/'db.sqlite')
            fetch=Mock(side_effect=RateLimited('fixture'))
            report=refresh(kb,'Gold,Silver',fetcher=fetch,pause=0)
            fetch.assert_called_once_with('Gold')
            self.assertIn('remaining requests deferred',report)
            self.assertIn('0/2 commodities refreshed',report)


class WikiPaceTests(unittest.TestCase):
    """Parallel knowledge downloads: Wiki API requests start at least PACE apart across threads."""
    def test_wiki_requests_are_spaced_and_other_hosts_are_not(self):
        from urllib.request import Request
        from sc_copilot import provider_retry as pr
        waits=[];clock=[100.0]
        pr._next_start[0]=0.0;self.addCleanup(pr._next_start.__setitem__,0,0.0)
        wiki=Request('https://api.star-citizen.wiki/api/items')
        self.assertEqual(pr.pace(wiki,sleep=waits.append,clock=lambda:clock[0]),0)
        self.assertAlmostEqual(pr.pace(wiki,sleep=waits.append,clock=lambda:clock[0]),pr.PACE)
        self.assertAlmostEqual(pr.pace(wiki,sleep=waits.append,clock=lambda:clock[0]),2*pr.PACE)
        self.assertEqual(pr.pace(Request('https://api.uexcorp.uk/x'),sleep=waits.append,clock=lambda:clock[0]),0)
        self.assertEqual(len(waits),2)
        clock[0]=200.0
        self.assertEqual(pr.pace(wiki,sleep=waits.append,clock=lambda:clock[0]),0)
        self.assertLessEqual(pr.PACE*10,1.0001)   # never more than 10 Wiki requests a second
