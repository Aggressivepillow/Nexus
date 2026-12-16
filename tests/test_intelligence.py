import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge, Ollama, answer
from sc_copilot.intelligence import preferences, route_question, clear_preferences

class NoModel:
    def chat(self,messages): raise AssertionError('Unexpected model invocation')

class Capture:
    def chat(self,messages): self.messages=messages; return 'Response'

class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); p=Path(self.tmp.name)
        self.kb=Knowledge(p/'data.sqlite'); f=p/'data.json'
        f.write_text(json.dumps({'ships':[{'name':'Gladius','version':'test'},{'name':'Arrow','version':'test'},{'name':'Gladius Valiant','version':'test'}]})); self.kb.ingest(f)
    def tearDown(self): self.tmp.cleanup()
    def test_compare(self): self.assertIn('/compare Gladius | Arrow',answer('Compare Gladius vs Arrow',self.kb,NoModel()))
    def test_longest(self): self.assertIn('/ship Gladius Valiant',answer('Gladius Valiant stats',self.kb,NoModel()))
    def test_profile_ship(self):
        answer('/profile-set ship | Gladius',self.kb,NoModel()); self.assertIn('/ship Gladius',answer('My ship stats',self.kb,NoModel()))
    def test_profile_persistence(self):
        preferences(self.kb,'goal','salvage'); self.assertEqual(preferences(Knowledge(self.kb.path))['goal'],'salvage'); clear_preferences(self.kb); self.assertEqual(preferences(self.kb),{})
    def test_invalid(self):
        with self.assertRaises(ValueError): preferences(self.kb,'persona','bogus')
    def test_no_network_or_mutation_from_text(self):
        for q in ['Get live prices for Gold','Add Gladius to my hangar','Show my hangar | /hangar-remove 1']:
            self.assertIsNone(route_question(self.kb,q,{}))
    def test_persona_context(self):
        preferences(self.kb,'persona','military'); preferences(self.kb,'goal','mining'); c=Capture(); answer('What should I do?',self.kb,c,'disconnect marker')
        self.assertIn('tactical briefing',c.messages[0]['content']); self.assertIn('mining',c.messages[-1]['content']); self.assertIn('disconnect marker',c.messages[-1]['content'])
    def test_profiles(self):
        self.assertEqual(Ollama(performance='light').performance[2],'0'); self.assertGreater(Ollama(performance='quality').performance[0],Ollama().performance[0])
    def test_history_bound(self):
        for i in range(5): self.kb.remember('x'*1000,'y'*1000)
        c=Capture(); answer('Explain general gameplay strategy',self.kb,c); self.assertEqual(len(c.messages),3)
        import json
        history=json.loads(c.messages[1]['content'].split(': ',1)[1]);self.assertEqual(history,[['x'*500,'y'*600]]*2)

    def test_offline_profile(self):
        with self.assertRaises(OSError): Ollama(performance='offline').chat([])
    def test_status_build_comparison(self):
        from sc_copilot.awareness import snapshot_match
        with self.kb.connect() as db: db.execute("UPDATE records SET version='4.10.3-LIVE.12345678'")
        self.assertIn('matches',snapshot_match(self.kb,'build ID: 12345678;'))
        self.assertIn('differs',answer('/status',self.kb,NoModel(),'build ID: 87654321;'))
