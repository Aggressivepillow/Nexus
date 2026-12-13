import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge,answer
from sc_copilot.player_tools import import_hangar,export_session
from sc_copilot.intelligence import preferences

class PlayerToolsTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.kb=Knowledge(self.root/'kb.sqlite')
    def ask(self,q):return answer(q,self.kb,None)
    def test_explore_and_persona(self):
        self.ask('explore on');self.ask('/profile-set persona | veteran');self.ask('/profile-set humor | low')
        self.assertEqual(preferences(self.kb)['explore'],'on');self.assertEqual(preferences(self.kb)['persona'],'veteran')
        self.ask('explore off');self.assertEqual(preferences(self.kb)['explore'],'off')
    def test_briefing_and_professions(self):
        self.assertIn('Player briefing',self.ask('What should I do right now?'));self.assertIn('towing',self.ask('/jobs'));self.assertIn('refinery',self.ask('/job mining'))
    def test_records(self):
        self.ask('/reputation-set Guild | Junior');self.assertIn('Guild: Junior',self.ask('/reputation'))
        self.ask('/shopping-set Medpen | 3');self.assertIn('Medpen: 3',self.ask('/shopping'));self.ask('/shopping-set Medpen | 0');self.assertIn('No local',self.ask('/shopping'))
    def test_range_and_claim(self):
        self.assertIn('40 distance units',self.ask('/range 100 | 20 | 2'));self.assertIn('Advisor input',self.ask('/range 100 | 20 | 0'))
        self.ask('/claim-set Gladius | 5');self.assertIn('Gladius: 5',self.ask('/claims'));self.ask('/claim-clear Gladius');self.assertIn('No local',self.ask('/claims'))
    def test_hangar_validation(self):
        p=self.root/'export.json';p.write_text(json.dumps({'ships':['Gladius',{'name':'Arrow'}]}));self.assertIn('Imported 2',import_hangar(self.kb,p));self.assertIn('Imported 0',import_hangar(self.kb,p));self.assertIn('Gladius',self.ask('/hangar'))
        p.write_text(json.dumps({'ships':['Other',{}]}));self.assertRaises(ValueError,import_hangar,self.kb,p);self.assertNotIn('Other',self.ask('/hangar'))
    def test_export(self):
        self.ask('/journal-add Test note');p=self.root/'journal.json';self.assertEqual(export_session(self.kb,p),1);self.assertEqual(json.loads(p.read_text())['entries'][0]['note'],'Test note');self.assertRaises(FileExistsError,export_session,self.kb,p)
