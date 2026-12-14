import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.crew_assignment import plan
from sc_copilot.gameplay import command


def scenario():
    return {'crew':[
        {'name':'Alex','available':True,'skills':{'pilot':95,'engineer':80},'equipment':['repair tool']},
        {'name':'Blair','available':True,'skills':{'pilot':70},'equipment':[]},
        {'name':'Casey','available':True,'skills':{'engineer':90},'equipment':[]},
        {'name':'Dev','available':False,'skills':{'engineer':100},'equipment':['repair tool']}],
        'roles':[
        {'slot':'Flight','skill':'pilot','minimum':60,'required':True,'priority':10,'equipment':[]},
        {'slot':'Repair','skill':'engineer','minimum':70,'required':True,'priority':10,'equipment':['repair tool']}],
        'absent':[]}


class CrewAssignmentTests(unittest.TestCase):
    def test_non_greedy_required_coverage(self):
        r=plan(scenario())
        self.assertTrue(r['all_required_filled'])
        self.assertEqual([a['player'] for a in r['assignments']],['Blair','Alex'])
        self.assertEqual(r['assignments'][1]['eligible'],['Alex'])

    def test_contingencies_and_absent(self):
        s=scenario();r=plan(s,contingencies=True)
        self.assertEqual([a['absent'] for a in r['contingencies']],['Alex','Blair'])
        self.assertTrue(all(a['result']['required_filled']==1 for a in r['contingencies']))
        s['absent']=['Alex'];self.assertFalse(plan(s)['all_required_filled'])

    def test_required_precedes_optional_priority(self):
        s=scenario();s['crew']=s['crew'][:1]
        s['roles'][0].update(required=False,priority=100)
        r=plan(s)
        self.assertEqual([a['player'] for a in r['assignments']],[None,'Alex'])

    def test_invalid_input_and_missing_gear(self):
        s=scenario();s['crew'][0]['equipment']=[]
        self.assertEqual(plan(s)['required_filled'],1)
        for change in ('duplicate','unknown','boolean'):
            s=scenario()
            if change=='duplicate':s['crew'][1]['name']='alex'
            elif change=='unknown':s['absent']=['Nobody']
            else:s['crew'][0]['skills']['pilot']=True
            with self.assertRaises(ValueError):plan(s)

    def test_commands_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            kb=Knowledge(Path(temp)/'kb.sqlite')
            output=command(kb,'/crew-contingencies '+json.dumps(scenario()))
            self.assertIn('Required slots: 2/2',output)
            self.assertIn('If Alex unavailable',output)
            with kb.connect() as db:
                self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='plan_crew'").fetchone())
