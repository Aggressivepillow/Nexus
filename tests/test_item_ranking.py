import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command

class ItemRankingTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'db.sqlite')
    def add(self,name,value,*,uuid=None,version='v1',index_version=None,unit=None,size=1):
        row={'name':name,'size':size,'version':version,'shield':{'max_health':value}}
        if uuid is not None:row['uuid']=uuid
        if unit is not None:row['field_units']={'shield.max_health':unit}
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('items_Shield',name,json.dumps(row),'fixture-source',index_version or version))
    def rank(self,size='1'):
        return command(self.kb,f'/item-find Shield | shield.max_health | desc | {size} | v1')
    def test_patch_coverage_and_sources(self):
        self.add('Small',10,uuid='small');self.add('Large',20,uuid='large')
        self.add('Missing',None);self.add('Wrong patch',900,version='v2')
        self.add('Mismatch',900,version='v2',index_version='v1')
        self.add('Other size',900,size=2)
        result=self.rank()
        self.assertIn('Large: 20',result)
        self.assertLess(result.index('Large:'),result.index('Small:'))
        self.assertIn('fixture-source',result)
        self.assertIn('1 missing/non-numeric',result)
        self.assertIn('1 inconsistent metadata',result)
        self.assertNotIn('Wrong patch:',result)
        self.assertNotIn('Mismatch:',result)
        self.assertNotIn('Other size:',result)
    def test_ambiguous_identities_excluded(self):
        self.add('Duplicate 1',1000,uuid='dup')
        self.add('Duplicate 2',2000,uuid='DUP')
        self.add('Same',500);self.add('same',600)
        self.add('Unique',10)
        result=self.rank()
        self.assertIn('4 ambiguous identity rows',result)
        self.assertIn('Unique: 10',result)
        self.assertNotIn('Duplicate 1:',result)
        self.assertNotIn('Same:',result)
    def test_mixed_and_missing_units_withhold_ranking(self):
        self.add('A',100,unit='HP');self.add('B',1,unit='kHP')
        self.assertIn('Ranking withheld',self.rank())
        self.assertIn('Comparison withheld',command(self.kb,'/item-compare Shield | A | B | shield.max_health'))
        self.add('C',50)
        self.assertIn('Ranking withheld',self.rank())
    def test_consistent_declared_units(self):
        self.add('A',100,unit='HP');self.add('B',200,unit='HP')
        result=self.rank()
        self.assertIn('Declared unit: HP; source semantics unverified',result)
        self.assertIn('B: 200',result)
        self.assertIn('units declared HP',command(self.kb,'/item-compare Shield | A | B | shield.max_health'))
