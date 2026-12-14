import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.fleet_recommend import compare
from sc_copilot.operation_review import review,patch_priorities
from sc_copilot.scenario_templates import example
from sc_copilot.sprint import parse_plan


class OperationReviewTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.kb=Knowledge(Path(t.name)/'kb.sqlite')

    def ship(self,name,version,cargo):
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',name,json.dumps({'name':name,'version':version,'cargo_capacity':cargo}),'fixture',version))

    def test_exact_patch_hangar_and_location(self):
        self.ship('Small','v1',10);self.ship('Small','v2',999)
        self.ship('Large','v1',50);self.ship('Ambiguous','v1',100);self.ship('Ambiguous','v1',200)
        with self.kb.connect() as db:
            db.execute('CREATE TABLE hangar (id INTEGER PRIMARY KEY,name TEXT,location TEXT)')
            db.executemany('INSERT INTO hangar(name,location) VALUES (?,?)',[('Small','A'),('Large','B'),('Ambiguous','A')])
        rows,unknown=compare(self.kb,'v1','cargo','any')
        self.assertEqual([r[1] for r in rows],['Large','Small'])
        self.assertEqual(rows[1][3],10)
        self.assertEqual(unknown[0][1],'Ambiguous')
        self.assertEqual(len(compare(self.kb,'v1','cargo','A')[0]),1)

    def test_integrated_crew_hold(self):
        scenario=json.loads(example('/operation-review'))
        self.assertIn('Entered crew and route constraints matched',review(scenario))
        scenario['crew']['crew'][0]['available']=False
        self.assertIn('HOLD: required crew coverage incomplete',review(scenario))
        self.assertIn('conditional',command(self.kb,'/operation-review '+json.dumps(scenario)))

    def test_patch_priorities_and_no_network(self):
        self.ship('Small','v1',10)
        r=patch_priorities(self.kb,'v2')
        self.assertIn('ships: 0/1 exact-tagged',r)
        self.assertIn('locations: 0/0',r)
        self.assertIn('No internet request',r)

    def test_templates_are_independent(self):
        a=json.loads(example('/crew-assignment'));a['crew'].clear()
        self.assertTrue(json.loads(example('/crew-assignment'))['crew'])
        self.assertFalse(example('/help'))

    def test_readonly_model_tool(self):
        self.assertEqual(parse_plan('{"calls":[{"tool":"hangar_recommend","args":["v1","cargo","any"]}]}'),['/hangar-recommend v1 | cargo | any'])
        with self.assertRaises(ValueError):parse_plan('{"calls":[{"tool":"activity_record","args":[]}]}')
