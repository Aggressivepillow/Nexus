import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.operation_decision import review
from sc_copilot.profession_workflow import requirements

class OperationDecisionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.kb=Knowledge(Path(tmp.name)/'db.sqlite')
        self.obj={'history':{'patch':'v1','ship':'Vulture','location':'Stanton','minutes':60,'max_loss':100,'min_attempts':3,'min_completion':60,'candidates':[{'activity':'salvage','confirmed':True}]},'profession':'salvage','checks':{k:'confirmed' for k in requirements('salvage')},'fuel':{'remaining':100,'required':50,'reserve':20},'crew_roles':[]}
    def test_unknown_evidence(self):
        r=review(self.kb,self.obj)
        self.assertIn('REVIEW REQUIRED',r)
        self.assertIn('Exact-patch ship identity missing or ambiguous',r)
        self.assertIn('No manual maintenance readings',r)
    def test_blocker_precedence(self):
        self.obj['fuel']['remaining']=60
        self.obj['checks']['equipment']='blocked'
        r=review(self.kb,self.obj)
        self.assertIn('Vulture: HOLD.',r)
        self.assertIn('HOLD: Profession equipment',r)
        self.assertIn('HOLD: Entered fuel budget below',r)
    def test_crew_unknown(self):
        self.obj['crew_roles']=['Pilot']
        self.assertIn('Crew pilot: readiness missing, stale or ambiguous',review(self.kb,self.obj))
    def test_snapshot_and_condition(self):
        row={'name':'Vulture','version':'v1','power':{'generation_segments':10,'used_segments_shields':5,'used_segments_quantum':5},'cooling':{'generation_segments':10,'used_segments_shields':5,'used_segments_quantum':5}}
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Vulture',json.dumps(row),'fixture','v1'))
            db.execute('CREATE TABLE IF NOT EXISTS conditions (ship TEXT,component TEXT,percent REAL,threshold REAL)')
            db.execute('INSERT INTO conditions (ship,component,percent,threshold) VALUES (?,?,?,?)',('Vulture','Cooler',20,50))
        self.assertIn('HOLD: 1 manual maintenance',review(self.kb,self.obj))
        with self.kb.connect() as db:db.execute('UPDATE conditions SET percent=90')
        self.assertIn('ENTERED CHECKS MATCHED',review(self.kb,self.obj))
    def test_command(self):
        self.assertIn('Integrated operation decision review',command(self.kb,'/operation-decision '+json.dumps(self.obj)))
        self.obj['profession']='mining'
        with self.assertRaises(ValueError):review(self.kb,self.obj)
