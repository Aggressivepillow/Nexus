import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.voice_vocabulary import candidates,hint_text,valid_term,MAX_CHARS,MAX_TERMS
from sc_copilot.voice_training import evaluate
from sc_copilot.voice import RATE

class VoiceVocabularyTests(unittest.TestCase):
    def test_hint_bounds_and_deduplication(self):
        self.assertEqual(hint_text(['Gladius','gladius','bad\nname','Orison']),'Gladius, Orison')
        self.assertFalse(valid_term('123'))
        hints=hint_text(['Ship '+str(i) for i in range(100)])
        self.assertLessEqual(len(hints),MAX_CHARS)
        self.assertLessEqual(len(hints.split(', ')),MAX_TERMS)

    def test_local_candidates_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            kb=Knowledge(Path(tmp)/'test.sqlite')
            with kb.connect() as db:
                db.executemany('INSERT INTO records VALUES (?,?,?,?,?)',[
                    ('ships','Gladius','{}','fixture','v1'),
                    ('ships','Gladius','{}','fixture','v2'),
                    ('ships','Gladius Valiant','{}','fixture','v1'),
                    ('lore','Gladius hidden','{}','fixture','v1'),
                    ('items_Shield','Gladius shield','{}','fixture','v1')])
            result=candidates(kb,'Gladius')
            self.assertEqual(result[0],'Gladius')
            self.assertEqual(set(result),{'Gladius','Gladius Valiant','Gladius shield'})
            with self.assertRaises(ValueError):candidates(kb,'x\n')

    def test_training_passes_opt_in_hints(self):
        class Fake:
            def transcribe(self,pcm,path,*,cpu_threads,vocabulary):
                self.terms=vocabulary
                return 'Gladius'
        f=Fake()
        result=evaluate(f,b'\x00\x00'*RATE,'local','Gladius',vocabulary=('Gladius',))
        self.assertEqual(f.terms,('Gladius',))
        self.assertIn('Vocabulary assistance: enabled',result)
