import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command


class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name); self.kb=Knowledge(root/'db')
        ship={'name':'Ship','version':'v','power':{'generation_segments':10,'used_segments_shields':12,'used_segments_quantum':8},'cooling':{'generation_segments':20,'used_segments_shields':6},'ports':[{'name':'port','editable':True,'sizes':{'min':1,'max':1},'compatible_types':[{'type':'WeaponGun','sub_types':['Gun']}],'port_tags':[]}]}
        def gun(name,size=1,tags=None,version='v'):
            return {'name':name,'type':'WeaponGun','sub_type':'Gun','size':size,'version':version,'required_tags':tags if tags is not None else []}
        snapshot=root/'kb.json'; snapshot.write_text(json.dumps({'ships':[ship],'locations':[{'name':n} for n in ['A','B','C','D']],'items_WeaponGun':[gun('Good'),gun('Oversize',2),gun('Tag',tags=['special']),gun('Old',version='old')]}));self.kb.ingest(snapshot)
    def cmd(self,q):return command(self.kb,q)
    def test_resources(self):
        r=self.cmd('/resources Ship'); self.assertIn('-2.00 segments',r);self.assertIn('+2.00 segments',r);self.assertIn('cooling / quantum: unknown',r)
    def test_fit(self):
        self.assertIn('candidate only',self.cmd('/check-fit Ship | port | WeaponGun | Good'))
        self.assertIn('size outside bounds',self.cmd('/check-fit Ship | port | WeaponGun | Oversize'))
        self.assertIn('required item tag absent',self.cmd('/check-fit Ship | port | WeaponGun | Tag'))
        self.assertIn('patch mismatch',self.cmd('/check-fit Ship | port | WeaponGun | Old'))
    def test_route(self):
        for q in ['/leg-set A | C | 20','/leg-set a | B | 5','/leg-set B | C | 6']:self.assertIn('Saved',self.cmd(q))
        self.assertIn('A → B → C: 11 min',self.cmd('/navigate A | C'))
        self.assertIn('No connected',self.cmd('/navigate C | A'))
        self.assertIn('No connected',self.cmd('/navigate A | D'))
        self.cmd('/leg-remove a | B');self.assertIn('A → C: 20 min',self.cmd('/navigate A | C'))
    def test_bad_leg(self):
        for q in ['/leg-set A | B | nan','/leg-set A | B | -2','/leg-set A | a | 1','/leg-set A | Unknown | 1']:self.assertIn('Advisor input',self.cmd(q))
    def test_itinerary_dependency(self):
        self.cmd('/task-set B | 5 | 100 | A');self.cmd('/task-set A | 10 | 20');self.cmd('/task-set D | 2 | 1000 | Missing')
        r=self.cmd('/itinerary 15'); self.assertIn('1. A:',r);self.assertIn('2. B:',r);self.assertIn('120 UEC',r);self.assertIn('Unscheduled (budget/dependency): D',r)
        self.assertIn('Unscheduled (budget/dependency): A, B, D',self.cmd('/itinerary 5'))
    def test_cycle(self):
        self.cmd('/task-set A | 1 | 1 | B');self.cmd('/task-set B | 1 | 1 | A');self.assertIn('Unscheduled (budget/dependency): A, B',self.cmd('/itinerary 60'))
    def test_crew_and_explore(self):
        self.cmd('/crew-set Pilot | Player');self.assertIn('Pilot: Player',self.cmd('/crew'));self.cmd('/crew-remove Pilot');self.assertNotIn('Player',self.cmd('/crew'))
        self.assertIn('Snapshot lead',self.cmd('/explore A'))
    def test_help(self):self.assertIn('/check-fit',self.cmd('/help'))
