import io,json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.index_refresh import fetch_index
from sc_copilot.blueprint_knowledge import normalize

class Opener:
    def __init__(self,row):self.row=row
    def open(self,*args,**kwargs):
        return io.BytesIO(json.dumps({'data':[self.row],'meta':{'total':1,'last_page':1,'current_page':1}}).encode())

class BlueprintTests(unittest.TestCase):
    def test_acquisition_and_query(self):
        raw={'uuid':'fixture-1','output':{'name':'Example item'},'version':'v1','ingredients':[{'commodity':{'name':'Example material'},'amount':2,'unit':'fixture units'}],'craft_time_seconds':10}
        row=fetch_index('blueprints_index','v1',opener=Opener(raw),pause=0)[0]
        self.assertEqual(row['name'],'Example item')
        self.assertEqual(row['requested_version'],'v1')
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            with kb.connect() as db:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('blueprints_index',row['name'],json.dumps(row),'fixture','v1'))
            result=command(kb,'/blueprint v1 | Example item')
            self.assertIn('Example material',result)
            self.assertIn('returned exact-version tag',result)
            self.assertIn('0 matching',command(kb,'/blueprint v2 | Example item'))
        raw.pop('version')
        self.assertNotIn('version',fetch_index('blueprints_index','v1',opener=Opener(raw),pause=0)[0])
        with self.assertRaises(ValueError):normalize({'uuid':'x','output':{'name':'X'},'ingredients':'bad'})
