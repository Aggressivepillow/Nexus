import sqlite3
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.intelligence import preferences
from sc_copilot.memory_state import clear_personal
from sc_copilot.operational_lessons import command,relevant
from sc_copilot.sprint import relevant_history
from sc_copilot.voice_profiles import save,names

class MemoryBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.kb=Knowledge(Path(self.tmp.name)/'test.sqlite')

    def test_stale_generation_rejected_after_clear_or_new_session(self):
        for reset in (self.kb.clear_history,self.kb.new_session,lambda:clear_personal(self.kb)):
            stamp=self.kb.memory_stamp()
            reset()
            self.kb.remember('stale','answer',stamp=stamp)
            self.assertFalse(any(q=='stale' for q,a in self.kb.history()))
            self.kb.remember('fresh','answer',stamp=self.kb.memory_stamp())
            self.assertEqual(self.kb.history()[-1],('fresh','answer'))

    def test_private_transition_blocks_inflight_answer_even_after_disable(self):
        stamp=self.kb.memory_stamp()
        preferences(self.kb,'private','on')
        private_stamp=self.kb.memory_stamp()
        preferences(self.kb,'private','off')
        self.kb.remember('old','answer',stamp=stamp)
        self.kb.remember('private','answer',stamp=private_stamp)
        self.assertEqual(self.kb.history(),[])
        self.kb.remember('new','answer',stamp=self.kb.memory_stamp())
        self.assertEqual(self.kb.history(),[('new','answer')])

    def test_retrieval_respects_current_privacy(self):
        for i in range(4):self.kb.remember('mining question '+str(i),'mining answer')
        command(self.kb,'/lesson-add',['mining','mining practice'])
        stale_profile={'memory':'on','private':'off'}
        self.assertTrue(self.kb.recent_context())
        self.assertTrue(relevant_history(self.kb,'mining'))
        self.assertTrue(relevant(self.kb,'mining',stale_profile))
        preferences(self.kb,'private','on')
        self.assertEqual(self.kb.recent_context(),[])
        self.assertEqual(relevant_history(self.kb,'mining'),[])
        self.assertEqual(relevant(self.kb,'mining',stale_profile),[])

    def test_atomic_personal_clear_preserves_privacy_and_unrelated_data(self):
        self.kb.remember('personal','answer')
        preferences(self.kb,'ship','Gladius')
        preferences(self.kb,'private','on')
        command(self.kb,'/lesson-add',['general','private lesson'])
        save(self.kb,'Test',['Gladius'],[])
        with self.kb.connect() as db:
            db.execute('CREATE TABLE context_slots (name TEXT)')
            db.execute("INSERT INTO context_slots VALUES ('personal')")
            db.execute('CREATE TABLE unrelated (value TEXT)')
            db.execute("INSERT INTO unrelated VALUES ('retain')")
        clear_personal(self.kb)
        self.assertEqual(self.kb.history(),[])
        self.assertEqual(preferences(self.kb),{'private':'on'})
        self.assertEqual(names(self.kb),())
        with self.kb.connect() as db:
            for table in ('context_slots','operational_lessons','conversation_scope'):
                self.assertEqual(db.execute('SELECT count(*) FROM '+table).fetchone()[0],0)
            self.assertEqual(db.execute('SELECT value FROM unrelated').fetchone()[0],'retain')

    def test_atomic_clear_rolls_back_on_late_failure(self):
        self.kb.remember('retain on failure','answer')
        command(self.kb,'/lesson-add',['general','retain lesson'])
        preferences(self.kb,'ship','Gladius')
        stamp=self.kb.memory_stamp()
        with self.kb.connect() as db:
            db.execute("CREATE TRIGGER prevent_preference_delete BEFORE DELETE ON preferences BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
        with self.assertRaises(sqlite3.DatabaseError):clear_personal(self.kb)
        self.assertEqual(self.kb.history(),[('retain on failure','answer')])
        self.assertEqual(preferences(self.kb)['ship'],'Gladius')
        self.assertEqual(self.kb.memory_stamp(),stamp)
        with self.kb.connect() as db:self.assertEqual(db.execute('SELECT count(*) FROM operational_lessons').fetchone()[0],1)
