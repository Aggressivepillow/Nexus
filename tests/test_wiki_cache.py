import io, sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock
from urllib.request import Request
from urllib.error import HTTPError
from sc_copilot.core import Knowledge
from sc_copilot.knowledge_sync import status
from sc_copilot.provider_retry import RetryBudget
from sc_copilot.wiki_cache import during_sync

URL='https://api.star-citizen.wiki/api/vehicles?version=A&page=1'

class CacheTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'knowledge.sqlite'
        self.kb=Knowledge(self.path)
        self.opener=Mock()
    def read(self,url=URL,limit=100):
        return RetryBudget().read(self.opener,Request(url),timeout=1,limit=limit)
    def seed(self,headers=None):
        response=io.BytesIO(b'{"data":[1]}')
        response.headers=headers or {'ETag':'"one"'}
        self.opener.open.return_value=response
        with during_sync(self.kb) as state:
            self.read()
        return state
    def unchanged(self):
        self.opener.open.side_effect=HTTPError(URL,304,'same',{},io.BytesIO())
    def test_restart_and_304(self):
        self.seed()
        self.unchanged()
        with during_sync(Knowledge(self.path)) as stats:
            self.assertEqual(self.read(),b'{"data":[1]}')
        self.assertEqual(stats['reused'],1)
        self.assertEqual(self.opener.open.call_args.args[0].get_header('If-none-match'),'"one"')
    def test_changed_page_replaces_previous(self):
        self.seed()
        self.seed({'ETag':'"two"'})
        self.unchanged()
        with during_sync(self.kb):self.read()
        self.assertEqual(self.opener.open.call_args.args[0].get_header('If-none-match'),'"two"')
    def test_isolation_and_bounds(self):
        self.seed()
        self.unchanged()
        with during_sync(self.kb):
            for url in (URL+'0',URL.replace('=A','=B'),URL.replace('wiki','other')):
                with self.assertRaises(HTTPError):self.read(url)
            with self.assertRaises(HTTPError):self.read(limit=2)
        with self.assertRaises(HTTPError):self.read()
    def test_no_store_and_corruption(self):
        self.seed()
        self.seed({'ETag':'"a"','Cache-Control':'no-store'})
        self.unchanged()
        with during_sync(self.kb),self.assertRaises(HTTPError):self.read()
        self.opener.open.side_effect=None
        state=self.seed()
        db=sqlite3.connect(state['path'])
        db.execute("UPDATE pages SET body=x'41'");db.commit();db.close()
        self.unchanged()
        with during_sync(self.kb),self.assertRaises(HTTPError):self.read()
    def test_timestamp_and_outage(self):
        self.seed({'Last-Modified':'Mon, 12 Oct 2026 00:00:00 GMT'})
        self.unchanged()
        with during_sync(self.kb):self.read()
        self.assertTrue(self.opener.open.call_args.args[0].has_header('If-modified-since'))
        self.opener.open.side_effect=OSError('offline')
        with during_sync(self.kb),self.assertRaises(OSError):self.read()
    def test_local_search_survives_restart(self):
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Fixture','Cargo','source','1'))
        kb=Knowledge(self.path)
        self.assertTrue(kb.search('Fixture'))
        self.assertIn(str(self.path.resolve()),status(kb))
