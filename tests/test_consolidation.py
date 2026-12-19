"""Consolidation tests: catalog discovery, data boundaries and model-free operation."""
import ast
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from sc_copilot.core import Knowledge, answer
from sc_copilot.gameplay import command, split_args
from sc_copilot.intelligence import preferences, route_question
from sc_copilot.planner_catalog import ENTRIES, CATEGORIES, search
from sc_copilot.sprint import TOOLS, parse_plan


class ConsolidationTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory(); self.addCleanup(root.cleanup)
        self.kb = Knowledge(Path(root.name)/'data.sqlite')

    def test_catalog_unique_and_registered(self):
        # Source-level inventory check, not a claim that every advisor's behavior is covered.
        root=Path(__file__).resolve().parents[1]/'sc_copilot'
        strings=set()
        for p in root.glob('*.py'):
            if p.name=='planner_catalog.py':continue
            strings.update(n.value for n in ast.walk(ast.parse(p.read_text(encoding='utf-8'))) if isinstance(n,ast.Constant) and isinstance(n.value,str))
        self.assertEqual(len(ENTRIES),214)
        self.assertEqual(len({e.verb for e in ENTRIES}),214)
        self.assertTrue(all(e.verb in strings for e in ENTRIES))
        self.assertEqual(len(CATEGORIES),7)
        counts=Counter(e.effect for e in ENTRIES)
        self.assertEqual(counts,{'Local advisor':158,'Changes local records':54,'Internet request':1,'Internet + local cache':1})
        by_verb={e.verb:e for e in ENTRIES}
        for verb in ('/outage-recovery','/saved-outage-recovery','/fuel-trip-estimate','/fuel-round-trip','/fuel-round-trip-estimate','/expedition-replan','/crew-pair-contingencies','/crew-operation-briefing'):
            self.assertEqual(by_verb[verb].effect,'Local advisor')
        for verb,*_ in TOOLS.values():
            if verb in by_verb:self.assertEqual(by_verb[verb].effect,'Local advisor')

    def test_catalog_search(self):
        self.assertEqual([e.verb for e in search('/joint-save')],['/joint-save'])
        self.assertEqual(len(search(category='Navigation & fuel')),21)
        self.assertFalse(search('zz-no-advisor'))
        self.assertIn('/joint-save',command(self.kb,'/planner-help joint-save'))
        self.assertIn('Changes local records',command(self.kb,'/planner-help joint-save'))

    def test_planner_effect_filters_and_exact_command_order(self):
        from sc_copilot.planner_catalog import EFFECTS, confirmation_required, Entry
        self.assertEqual(len(EFFECTS),4)
        for effect in EFFECTS:
            entries=search(effect=effect)
            self.assertTrue(entries)
            self.assertTrue(all(e.effect==effect for e in entries))
            self.assertTrue(all(confirmation_required(e)==(effect!='Local advisor') for e in entries))
        self.assertEqual(search('/crew-assignment',effect='Changes local records'),())
        self.assertEqual(search('/expedition-plan')[0].verb,'/expedition-plan')
        self.assertEqual(search(' /CREW-OBJECTIVES ')[0].verb,'/crew-objectives')
        subset=search('crew',category='Crew & player records',effect='Local advisor')
        self.assertTrue(subset)
        self.assertTrue(all(e.category=='Crew & player records' and e.effect=='Local advisor' for e in subset))
        self.assertTrue(confirmation_required(Entry('Unknown','/unknown','','Unknown','Unclassified')))

    def test_json_tail_preserved(self):
        raw='{"name":"A|B"}'
        self.assertEqual(split_args('/configuration-save','Name | Gladius | '+raw),['Name','Gladius',raw])
        self.assertEqual(split_args('/mission-chain',raw),[raw])
        self.assertEqual(split_args('/ship','A | B'),['A','B'])
        with patch('sc_copilot.mission_economy.chain',return_value='test') as run:
            self.assertEqual(command(self.kb,'/mission-chain '+raw),'test');run.assert_called_once_with({'name':'A|B'})

    def test_scenario_json_strict(self):
        from sc_copilot.engineering import decode
        for raw in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":1e999}', '['*2000+']'*2000):
            with self.assertRaises(ValueError):decode(raw)
        self.assertEqual(decode('{"x":"a|b"}'),{'x':'a|b'})

    def test_model_plan_strict(self):
        for raw in ('{"calls":[],"calls":[{"tool":"ship","args":["Gladius"]}]}', '{"calls":[{"tool":"ship","tool":"crew","args":[]}]}', '{"calls":NaN}', '['*2000+']'*2000):
            with self.assertRaises(ValueError):parse_plan(raw)
        self.assertEqual(parse_plan('{"calls":[{"tool":"ship","args":["Gladius"]}]}'),['/ship Gladius'])

    def test_recent_context_projection_and_offline(self):
        self.kb.remember('q'*10000,'a'*1000000)
        self.assertEqual(self.kb.recent_context(),[('q'*500,'a'*600)])
        self.assertEqual(len(self.kb.history()[0][1]),1000000)
        preferences(self.kb,'performance','offline')
        preferences(self.kb,'tools','on');preferences(self.kb,'memory','on')
        class Never:
            def chat(self,messages):raise AssertionError('offline must not call any provider')
        with patch.object(self.kb,'recent_context',side_effect=AssertionError('offline must not retrieve context')):
            self.assertIn('Knowledge-only mode',answer('ordinary question',self.kb,Never()))
        self.assertIn('8,000 characters',answer('x'*8001,self.kb,Never()))
        self.assertIn('33,000-character',answer('x'*33001,self.kb,Never()))

    def test_readonly_contextual_routing(self):
        with self.kb.connect() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Gladius',json.dumps({'name':'Gladius','version':'test'}),'test','test'))
        self.assertIn('/ship-signatures Gladius',route_question(self.kb,'Show signatures for Gladius',{}))
        self.assertIn('/redundancy Gladius',route_question(self.kb,'Gladius redundancy',{}))
        self.assertIsNone(route_question(self.kb,'Buy components for Gladius',{}))


    def test_original_feature_matrix_and_closure_ids(self):
        root=Path(__file__).resolve().parents[1]/'docs'
        rows=[line.split('|') for line in (root/'FEATURE-ACCEPTANCE.md').read_text(encoding='utf-8').splitlines() if line.startswith('| F') and line[3:6].isdigit()]
        self.assertEqual([r[1].strip() for r in rows],[f'F{i:03d}' for i in range(1,96)])
        statuses={r[1].strip():r[3].strip() for r in rows}
        self.assertEqual(Counter(statuses.values()),{'Implemented':25,'Partial':54,'Desktop equivalent':8,'Gated / deferred':2,'Retired':6})
        closure=[line.split('|')[1].strip() for line in (root/'FEATURE-CLOSURE.md').read_text(encoding='utf-8').splitlines() if line.startswith('| F') and line[3:6].isdigit()]
        self.assertCountEqual(closure,[i for i,s in statuses.items() if s in ('Partial','Gated / deferred')])
