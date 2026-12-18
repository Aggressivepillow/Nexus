import json
import shutil
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.hangar_formats import from_json,from_csv,is_json_export,clean,flag
from sc_copilot.player_tools import import_hangar

FIXTURES=Path(__file__).resolve().parent/'fixtures'


class ParseTests(unittest.TestCase):
    def test_json_fixture(self):
        items=from_json(json.loads((FIXTURES/'hangarxplor-shiplist.json').read_text(encoding='utf-8')))
        self.assertEqual([i.name for i in items],['Cutlass Black','Aurora MR','Aurora MR','Mystery Hull'])
        first=items[0]
        self.assertEqual((first.custom,first.manufacturer,first.pledge_id,first.lti,first.warbond,first.cost),('Night Owl','Drake Interplanetary','10000001',True,False,'$110.00 USD'))
        self.assertIsNone(items[1].custom);self.assertTrue(items[1].warbond)
        self.assertFalse(items[3].recognised)

    def test_csv_fixture(self):
        items=from_csv((FIXTURES/'hangarxplor-shiplist.csv').read_text(encoding='utf-8'))
        self.assertEqual([(i.name,i.lti,i.warbond,i.pledge_id) for i in items],[('Night Owl',True,False,'10000001'),('Aurora MR',False,True,'10000002')])

    def test_rejects(self):
        self.assertFalse(is_json_export([]));self.assertFalse(is_json_export({'ships':[]}));self.assertFalse(is_json_export([{'name':'x'}]))
        for bad in ([{'entity_type':'ship','pledge_id':'1','name':''}],[{'entity_type':'ship','pledge_id':'1','name':'A','lti':'maybe'}],
                    [{'entity_type':'ship','pledge_id':'1','name':'A'*200}],[{'entity_type':'ship','pledge_id':'1','name':{'x':1}}],
                    [{'entity_type':'ship','pledge_id':'1','name':'A'}]*1001):
            with self.assertRaises(ValueError):from_json(bad)
        for bad in ('Name,Ship\nx,y','Manufacturer, Ship, Lti, Warbond, ID, Pledge, Cost, Date\na,b,true',
                    'Manufacturer, Ship, Lti, Warbond, ID, Pledge, Cost, Date\na,,true,false,1,p,c,d',''):
            with self.assertRaises(ValueError):from_csv(bad)
        self.assertEqual(clean(None),'');self.assertEqual(clean(12),'12');self.assertTrue(flag(' TRUE '))
        with self.assertRaises(ValueError):clean('a\x00b')


class ImportTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.root=Path(folder.name)
        self.kb=Knowledge(self.root/'kb.sqlite')
        with self.kb.connect() as db:
            for name in ('Cutlass Black','Aurora MR'):
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',name,json.dumps({'name':name,'version':'v1'}),'fixture','v1'))

    def copy(self,name):
        target=self.root/name;shutil.copy(FIXTURES/name,target);return target

    def hangar(self):
        with self.kb.connect() as db:return sorted(n for n, in db.execute('SELECT name FROM hangar'))

    def test_json_import_idempotent_with_duplicates_and_pledges(self):
        path=self.copy('hangarxplor-shiplist.json')
        text=import_hangar(self.kb,path)
        self.assertIn('4 ships read, 4 added',text);self.assertIn('4 pledge items recorded',text)
        self.assertIn('1 with lifetime insurance, 1 from warbond',text)
        self.assertIn('Not found in the knowledge base',text);self.assertIn('Mystery Hull',text)
        self.assertEqual(self.hangar(),['Aurora MR','Aurora MR','Cutlass Black','Mystery Hull'])   # Two Auroras from two pledges kept.
        again=import_hangar(self.kb,path)
        self.assertIn('0 added',again);self.assertIn('0 pledge items',again)
        self.assertEqual(len(self.hangar()),4)
        with self.kb.connect() as db:
            row=db.execute("SELECT ship,custom_name,lti,cost FROM hangar_pledge_items WHERE pledge_id='10000001'").fetchone()
        self.assertEqual(row,('Cutlass Black','Night Owl',1,'$110.00 USD'))

    def test_csv_import_notes_custom_names(self):
        text=import_hangar(self.kb,self.copy('hangarxplor-shiplist.csv'))
        self.assertIn('2 ships read, 2 added',text);self.assertIn('custom ship names',text)
        self.assertIn('Night Owl',text)   # Custom name cannot be matched to a model from the CSV alone.

    def test_normalized_format_still_works(self):
        p=self.root/'export.json';p.write_text(json.dumps({'ships':['Gladius']}))
        self.assertIn('Imported 1',import_hangar(self.kb,p))


if __name__=='__main__':unittest.main()
