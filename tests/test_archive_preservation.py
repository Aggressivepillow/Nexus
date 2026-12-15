import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.index_refresh import merge_index,fetch_index,export_index
from sc_copilot.provider_details import detail_coverage,fetch_detail
from sc_copilot.lifeform_index import export,PROVIDER

class Opener:
    def __init__(self,payload):self.payload=payload
    def open(self,*args,**kwargs):return io.BytesIO(json.dumps(self.payload).encode())

class ArchivePreservationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.kb=Knowledge(self.root/'db.sqlite')
    def test_archive_preserves_absent_records(self):
        for cat in ('galactapedia_index','comm_links_index'):
            with self.subTest(cat=cat):
                old=[{'id':1,'title':'Old','local':'keep'},{'id':2,'title':'Absent'}]
                incoming=[{'id':1,'title':'Updated'},{'id':3,'title':'New'}]
                result,retained=merge_index(cat,old,incoming,'')
                self.assertEqual(retained,1)
                self.assertEqual(result,[{'id':1,'title':'Updated','local':'keep'},old[1],incoming[1]])
    def test_commodity_scope_and_missing_returned_version(self):
        old=[{'uuid':'x','name':'Old','requested_version':'v1','version':'v1'},
             {'uuid':'x','name':'Historical','requested_version':'v0','version':'v0'},
             {'uuid':'y','name':'Absent','requested_version':'v1'}]
        result,retained=merge_index('commodities_index',old,[{'uuid':'x','name':'New','requested_version':'v1'}],'v1')
        self.assertEqual(retained,2)
        self.assertNotIn('version',result[0])
        self.assertEqual(result[1:],old[1:])
        with self.assertRaises(ValueError):merge_index('commodities_index',old+old,[],'v1')
    def test_invalid_provider_metadata(self):
        for row in ({'uuid':'x','name':'Gold','version':'v1','game_version':'v2'},
                    {'uuid':'x','name':'Gold','version':'','game_version':'v1'}):
            with self.assertRaises(ValueError):
                fetch_index('commodities_index','v1',opener=Opener({'data':[row],'meta':{'total':1,'last_page':1,'current_page':1}}),pause=0)
            with self.assertRaises(ValueError):
                fetch_detail('commodities_details','x','v1',opener=Opener({'data':row}))
        with self.assertRaises(ValueError):
            fetch_index('comm_links_index',opener=Opener({'data':[{'id':1,'title':'A'}],'meta':{'total':1,'last_page':1,'current_page':True}}),pause=0)
    def test_detail_coverage_checks_inner_identity(self):
        with self.kb.connect() as db:
            row={'uuid':'x','name':'Gold','requested_version':'v1','version':'v1','detail':{'uuid':'y','version':'v1'}}
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('commodities_details','Gold',json.dumps(row),'fixture','v1'))
        with self.assertRaisesRegex(ValueError,'identity metadata'):detail_coverage(self.kb,'commodities_details','v1')
    def test_manual_lifeform_refresh_preserves_absent_and_curated(self):
        old={'name':'Historical creature','provider':PROVIDER,'pageid':1,'wiki_revision':10,'diet':'curated'}
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('creatures',old['name'],json.dumps(old),'fixture','Unknown'))
        def fetcher(category,**kwargs):
            return [{'name':'New '+category,'provider':PROVIDER,'pageid':2,'wiki_revision':20}]
        dest=self.root/'proposal.json'
        with patch('sc_copilot.lifeform_index.fetch',side_effect=fetcher):export(self.kb,dest)
        rows=json.loads(dest.read_text())['categories']['creatures']['records']
        self.assertIn(old,rows)
        self.assertEqual(len(rows),2)
