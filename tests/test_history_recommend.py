import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.activity_history import record
from sc_copilot.history_recommend import recommend
from sc_copilot.gameplay import command

class HistoricalRecommendationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.kb=Knowledge(Path(tmp.name)/'db.sqlite')
        self.obj=dict(patch='v1',ship='Vulture',location='Stanton',minutes=60,max_loss=100,min_attempts=3,min_completion=60,candidates=[dict(activity='salvage',confirmed=True),dict(activity='hauling',confirmed=True)])
    def add(self,activity,net=100,minutes=20,outcome='completed',patch='v1',ship='Vulture',location='Stanton'):
        record(self.kb,patch,activity,ship,location,str(minutes),str(max(net,0)),str(max(-net,0)),outcome)
    def test_context_and_rank(self):
        for _ in range(3):
            self.add('salvage',200)
            self.add('hauling',100)
            self.add('hauling',100000,patch='old')
            self.add('hauling',100000,ship='Other')
            self.add('hauling',100000,location='Pyro')
        r=recommend(self.kb,self.obj)
        self.assertIn('Qualified historical leads: salvage > hauling',r)
        self.assertIn('hauling: 3 attempts',r)
    def test_risk_and_duration(self):
        self.add('salvage',1000)
        self.add('salvage',1000)
        self.add('salvage',-101,minutes=61,outcome='failed')
        r=recommend(self.kb,self.obj)
        self.assertIn('observed loss exceeds limit',r)
        self.assertIn('longest observed attempt exceeds time budget',r)
        self.assertIn('Qualified historical leads: none',r)
    def test_completion_and_sample(self):
        self.add('salvage',500)
        self.add('salvage',-10,outcome='abandoned')
        self.add('salvage',-10,outcome='failed')
        self.add('hauling',1000)
        r=recommend(self.kb,self.obj)
        self.assertIn('observed completion below threshold',r)
        self.assertIn('insufficient matching history (1/3)',r)
    def test_unconfirmed_and_empty(self):
        self.obj['candidates'][0]['confirmed']=False
        self.assertIn('availability not confirmed',recommend(self.kb,self.obj))
        with self.kb.connect() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='activity_history'").fetchone())
    def test_command_and_validation(self):
        self.assertIn('Historical activity screening',command(self.kb,'/history-recommend '+json.dumps(self.obj)))
        self.obj['min_attempts']=True
        with self.assertRaises(ValueError):recommend(self.kb,self.obj)
