import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge,answer
from sc_copilot.intelligence import preferences,route_question
from sc_copilot.gameplay import command
from sc_copilot.operational_context import snapshot
from sc_copilot.expedition_register import save,advance
from sc_copilot.scenario_templates import example
from sc_copilot.setup import readiness


class OperationalContextTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.kb=Knowledge(Path(t.name)/'kb.sqlite')

    def trip(self):
        save(self.kb,'Trip','Example B',json.loads(example('/expedition-plan')))

    def test_context_excludes_player_names_and_completed_expeditions(self):
        self.trip();advance(self.kb,'Trip','start')
        preferences(self.kb,'ship','Example ship')
        command(self.kb,'/mission-add Test mission | 100 | 5 | Test faction')
        with self.kb.connect() as db:
            db.execute('CREATE TABLE plan_crew (role TEXT PRIMARY KEY, player TEXT NOT NULL)')
            db.execute('INSERT INTO plan_crew VALUES (?,?)',('Pilot','Private player'))
        r=snapshot(self.kb)
        self.assertEqual(r['crew_roles'],['Pilot'])
        self.assertNotIn('Private player',json.dumps(r))
        self.assertEqual(r['expeditions'][0]['confirmed_steps'],0)
        advance(self.kb,'Trip','confirm',1)
        self.assertEqual(snapshot(self.kb)['expeditions'],[])

    def test_preflight_without_ship(self):
        self.assertIn('Declare your exact ship',command(self.kb,'/operation-preflight'))
        self.assertIn('Declared operational context',route_question(self.kb,'show operational context',{}))

    def test_preflight_engineering_priorities(self):
        ship={'name':'Example','version':'v1','power':{'generation_segments':10,'used_segments_shields':12,'used_segments_quantum':8}}
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Example',json.dumps(ship),'fixture','v1'))
        preferences(self.kb,'ship','Example')
        report=command(self.kb,'/operation-preflight')
        self.assertIn('no manual component readings recorded',report)
        self.assertIn('power/shields: stock deficit -2',report)
        self.assertIn('cooling/shields: stock margin unknown',report)
        command(self.kb,'/condition-set Example | Plant A | 25 | 30')
        command(self.kb,'/condition-set Example | Cooler | 80 | 30')
        report=command(self.kb,'/operation-preflight')
        self.assertIn('1/2 recorded readings at or below',report)
        self.assertIn('Verify Plant A: 25% versus entered 30%',report)
        self.assertIn('unrecorded components remain unknown',report)

    def test_preflight_holds_conflicting_patch(self):
        ship={'name':'Example','version':'v1','game_version':'v2'}
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Example',json.dumps(ship),'fixture','v1'))
        preferences(self.kb,'ship','Example')
        report=command(self.kb,'/operation-preflight')
        self.assertIn('lacking a consistent exact patch',report)
        self.assertNotIn('Engineering review priorities',report)

    def test_followup_opt_in_and_private(self):
        self.trip()
        preferences(self.kb,'memory','on')
        answer('Review saved expedition Trip',self.kb,None)
        self.assertIn('Trip',route_question(self.kb,'what is next for that expedition?',preferences(self.kb)))
        with patch.object(self.kb,'recent_context',side_effect=AssertionError('no history access')):
            self.assertIsNone(route_question(self.kb,'what is next for that expedition?',{'memory':'on','private':'on'}))
            self.assertIsNone(route_question(self.kb,'what is next for that expedition?',{}))

    def test_bounded_repeated_expedition_followup(self):
        self.trip()
        preferences(self.kb,'memory','on')
        answer('Review saved expedition Trip',self.kb,None)
        self.assertIn('Offline advisor (/expedition-show Trip)',answer('what is the next expedition step?',self.kb,None))
        self.assertIn('Offline advisor (/expedition-show Trip)',answer('show that expedition again',self.kb,None))
        self.assertIsNone(route_question(self.kb,'what is the next expedition step?',preferences(self.kb)))
        answer('Review saved expedition Trip',self.kb,None)
        answer('Show my mission board',self.kb,None)
        self.assertIsNone(route_question(self.kb,'show that expedition again',preferences(self.kb)))

    def test_changed_adapter_requires_new_confirmation(self):
        a='luid_0x00000000_0x00000001';b='luid_0x00000000_0x00000002'
        preferences(self.kb,'gpu_adapter',a);preferences(self.kb,'gpu_bound','on')
        self.assertEqual(preferences(self.kb,'gpu_adapter',a)['gpu_bound'],'on')
        self.assertNotIn('gpu_bound',preferences(self.kb,'gpu_adapter',b))

    def test_setup_uses_local_validator_and_saved_policy(self):
        preferences(self.kb,'workload','gameplay')
        result=dict(readiness(self.kb,'example-cloud','balanced','',False))
        self.assertIn('Invalid model identifier',result['AI mode'])
        self.assertIn('not confirmed',result['Saved model policy'])
        self.assertIn('No model loaded',result['Local inference verification'])
