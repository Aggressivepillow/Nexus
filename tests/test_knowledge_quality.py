import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.knowledge_quality import report,source_kind

class KnowledgeQualityTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'db.sqlite')
    def add(self,category,row,version='v1',source='Imported snapshot'):
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,row.get('name',row.get('title','Unknown')),json.dumps(row),source,version))
    def test_version_and_provenance(self):
        self.add('ships',{'name':'A','uuid':'a','version':'v1'},source='https://example.invalid/a')
        self.add('ships',{'name':'B','uuid':'b','version':'v0'},version='v0')
        self.add('ships',{'name':'C'},version='Unknown')
        result=report(self.kb,'v1')
        self.assertIn('ships: 1/3 valid exact rows; 1 other-version; 1 unversioned',result)
        self.assertIn('1 HTTPS references; 0 other local labels; 2 unspecified',result)
        self.assertIn('1 missing UUID',result)
        self.assertIn('locations: 0/0',result)
    def test_identity_and_version_defects(self):
        for name in ('A','B'):self.add('ships',{'name':name,'uuid':'same','version':'v1'})
        self.add('ships',{'name':'C','uuid':'c','version':'v1','game_version':'v2'})
        self.add('items_Shield',{'name':'Wrong','uuid':'w','version':'v1','type':'Cooler'})
        result=report(self.kb,'v1')
        self.assertIn('1 repeated groups; 1 metadata mismatch',result)
        self.assertIn('1 type mismatch',result)
        self.assertIn('audit identity/schema before refresh',result)
    def test_archive_detail_and_lifeform_coverage(self):
        self.add('galactapedia_index',{'id':'1','title':'One'},version='Unknown')
        self.add('galactapedia_index',{'id':'2','title':'Two'},version='Unknown')
        self.add('galactapedia_details',{'id':'1','title':'One','detail':{'id':'1'}},version='Unknown')
        self.add('creatures',{'name':'Seed'},version='Unknown')
        result=report(self.kb,'v1')
        self.assertIn('galactapedia_details: 1/2 indexed identities with details; 1 missing',result)
        self.assertIn('Next IDs: 2',result)
        self.assertIn('creatures: 1 archive rows; 1 without stable page ID',result)
        self.assertIn('commodities_details: no matching index',result)
    def test_invalid_detail_and_limits(self):
        self.add('comm_links_details',{'id':1,'title':'Bad','detail':{'id':2}},version='Unknown')
        self.assertIn('comm_links_details: coverage withheld',report(self.kb,'v1'))
        with patch('sc_copilot.knowledge_quality.MAX_ROWS',0):
            with self.assertRaisesRegex(ValueError,'scan limit'):report(self.kb,'v1')
        with self.assertRaises(ValueError):report(self.kb,'unknown')
    def test_command_and_source_classification(self):
        self.assertIn('Knowledge quality report',command(self.kb,'/knowledge-quality v1'))
        self.assertEqual(source_kind('https://user@example.invalid'),'other local source label')
        self.assertEqual(source_kind('Imported snapshot'),'unspecified')
        self.assertIn('No network request',report(self.kb,'v1'))
