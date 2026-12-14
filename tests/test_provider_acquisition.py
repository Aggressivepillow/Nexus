import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from sc_copilot.core import Knowledge
from sc_copilot.provider_probe import probe
from sc_copilot.local_acquisition import propose
from sc_copilot.wiki_refresh import fetch_category


class Opener:
    def __init__(self,payload):
        self.payload=payload;self.requests=[]
    def open(self,request,timeout):
        self.requests.append(request.full_url)
        return io.BytesIO(json.dumps(self.payload).encode())


def envelope(row,**meta):
    return {'data':[row],'meta':{'total':1,'last_page':1,'current_page':1,**meta}}


class ProviderAcquisitionTests(unittest.TestCase):
    def test_mission_variant_filter_in_fetch_and_probe(self):
        row={'uuid':'one','title':'Test mission','version':'v1'}
        for operation in (fetch_category,probe):
            opener=Opener(envelope(row))
            operation('missions','v1',opener=opener)
            params=parse_qs(urlsplit(opener.requests[0]).query)
            self.assertEqual(params['filter[grouped]'],['false'])
            self.assertEqual(params['version'],['v1'])

    def test_probe_schema_mismatch_rejected(self):
        row={'uuid':'one','name':'Test ship','version':'v1','ports':[]}
        self.assertIn('matched',probe('ships','v1',opener=Opener(envelope(row)))['status'])
        for payload in (envelope({**row,'version':'v2'}),envelope(row,current_page=True),envelope({**row,'ports':None})):
            with self.assertRaises(ValueError):probe('ships','v1',opener=Opener(payload))

    def test_empty_or_excess_pagination_rejected(self):
        row={'uuid':'one','title':'Test mission','version':'v1'}
        for payload in ({'data':[],'meta':{'total':1,'last_page':2,'current_page':1}},
                        {'data':[row,{**row,'uuid':'two'}],'meta':{'total':1,'last_page':2,'current_page':1}}):
            with self.assertRaises(ValueError):fetch_category('missions','v1',opener=Opener(payload),pause=0)

    def test_verified_local_source_retains_historical_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);kb=Knowledge(root/'kb.sqlite')
            old={'uuid':'one','name':'Old','version':'v0'}
            with kb.connect() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Old',json.dumps(old),'fixture','v0'))
            new={'uuid':'one','name':'New','version':'v1'}
            source=root/'source.json';source.write_bytes(json.dumps({'ships':[new]}).encode())
            digest=hashlib.sha256(source.read_bytes()).hexdigest()
            target=root/'proposal.json'
            self.assertIn('No network request',propose(kb,source,digest,'v1',target))
            self.assertEqual(json.loads(target.read_text())['categories']['ships']['records'],[old,new])
            with kb.connect() as db:self.assertEqual(db.execute('SELECT count(*) FROM records').fetchone()[0],1)

    def test_local_source_hash_and_version_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);kb=Knowledge(root/'kb.sqlite')
            source=root/'source.json';source.write_bytes(b'{"ships":[{"uuid":"one","name":"Ship","version":"v1","game_version":"v2"}]}')
            target=root/'proposal.json'
            for digest in ('0'*64,hashlib.sha256(source.read_bytes()).hexdigest()):
                with self.assertRaises(ValueError):propose(kb,source,digest,'v1',target)
                self.assertFalse(target.exists())
