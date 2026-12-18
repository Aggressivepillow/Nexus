"""Wiki page cache limits: size cap eviction, uncacheable requests and a broken cache file."""
import io, sqlite3, tempfile, unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request

from sc_copilot import wiki_cache
from sc_copilot.core import Knowledge
from sc_copilot.provider_retry import RetryBudget
from sc_copilot.wiki_cache import during_sync

URL='https://api.star-citizen.wiki/api/vehicles?version=A&page='


class CacheLimitTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.kb=Knowledge(Path(tmp.name)/'knowledge.sqlite'); self.opener=Mock()
    def respond(self,body,headers):
        response=io.BytesIO(body); response.headers=headers; self.opener.open.side_effect=None; self.opener.open.return_value=response
    def read(self,request):
        return RetryBudget().read(self.opener,request,timeout=1,limit=1000)
    def pages(self,state):
        # closing(): a sqlite3 context manager only commits, and an open handle blocks temp cleanup on Windows
        with closing(sqlite3.connect(state['path'])) as db: return db.execute('SELECT count(*),sum(length(body)) FROM pages').fetchone()

    def test_oldest_pages_evicted_past_cap(self):
        with patch.object(wiki_cache,'CAP',100), during_sync(self.kb) as state:
            for page in range(1,6):
                self.respond(b'x'*40,{'ETag':f'"{page}"'}); self.read(Request(URL+str(page)))
            count,size=self.pages(state)
            self.assertLessEqual(size,100); self.assertEqual(count,2); self.assertEqual(state['downloaded'],5)
            self.respond(b'y'*101,{'ETag':'"big"'}); self.read(Request(URL+'9'))  # larger than the whole cache: not stored
            self.assertEqual(self.pages(state)[0],2)
            self.opener.open.side_effect=HTTPError(URL,304,'same',{},io.BytesIO())
            self.assertEqual(self.read(Request(URL+'5')),b'x'*40); self.assertEqual(state['reused'],1)
            with self.assertRaises(HTTPError): self.read(Request(URL+'1'))  # evicted, so no conditional request was made

    def test_requests_with_extra_headers_or_vary_star_bypass_cache(self):
        with during_sync(self.kb) as state:
            self.respond(b'{}',{'ETag':'"a"'}); self.read(Request(URL+'1',headers={'Authorization':'Bearer secret'}))
            self.assertEqual(state['downloaded'],0); self.assertFalse(state['path'].exists())
            self.respond(b'{}',{'ETag':'"a"','Vary':'*'}); self.read(Request(URL+'2'))
            self.assertEqual(self.pages(state)[0],0)

    def test_unreadable_cache_file_falls_back_to_live_download(self):
        with during_sync(self.kb) as state:
            state['path'].write_bytes(b'not a database'*100)
            self.respond(b'{"data":[]}',{'ETag':'"a"'})
            self.assertEqual(self.read(Request(URL+'1')),b'{"data":[]}')
            self.assertNotIn('If-none-match',self.opener.open.call_args.args[0].headers)

    def test_inactive_outside_sync(self):
        self.respond(b'{}',{'ETag':'"a"'}); self.read(Request(URL+'1'))
        self.assertFalse(self.kb.path.with_name(self.kb.path.name+'.wiki-cache.sqlite').exists())

    def test_validator_rejects_control_characters_and_oversize(self):
        for bad in (None,'','"a\r\nX-Evil: 1"','x'*513,'\u00e9'): self.assertEqual(wiki_cache.validator(bad),'')
        self.assertEqual(wiki_cache.validator('"ok"'),'"ok"')


if __name__=='__main__': unittest.main()
