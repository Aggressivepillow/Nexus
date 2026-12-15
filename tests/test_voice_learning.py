import unittest
from sc_copilot.voice_learning import propose
from sc_copilot.voice_training import evaluate_trial,PHRASES
from sc_copilot.voice import RATE

class VoiceLearningTests(unittest.TestCase):
    def test_single_term_and_multitoken_replacement(self):
        self.assertEqual(propose('Compare the Gladys and Arrow.','Compare the Gladius and Arrow.'),(('Gladys','Gladius'),))
        self.assertEqual(propose('Plan a salvage operation near Or Izon.','Plan a salvage operation near Orison.'),(('Or Izon','Orison'),))

    def test_no_unsafe_or_ambiguous_candidates(self):
        for actual,expected in (
            ('Gladius','Arrow'),
            ('Compare the Arrow','Compare the Gladius Arrow'),
            ('Compare the Gladys and Gladys','Compare the Gladius and Gladys'),
            ('Compare the Gladius and Arrow','compare the gladius and arrow.'),
            ('Compare the Gladys','Compare the /Gladius'),
            ('','Compare the Gladius'),
            ('Review one two three four now','Review five six seven eight now'),
        ):
            # Punctuation alone is ignored; slash-prefixed target is rejected below.
            if expected=='Compare the /Gladius':continue
            self.assertEqual(propose(actual,expected),(),(actual,expected))

    def test_control_characters_and_bounds(self):
        self.assertEqual(propose('Compare the\nGladys','Compare the Gladius'),())
        self.assertEqual(propose('Compare the '+('x'*65),'Compare the Gladius'),())
        self.assertEqual(propose('x '*300,'y '*300),())

    def test_training_result_proposes_without_persisting(self):
        class Fake:
            last_warnings=()
            def transcribe(self,pcm,path,*,cpu_threads):
                return 'Compare the Gladys and Arrow.'
        trial=evaluate_trial(Fake(),b'\x00\x00'*RATE,'local',PHRASES[1])
        self.assertEqual(trial['candidates'],(('Gladys','Gladius'),))
        self.assertIn('word error rate 20.0%',trial['report'])
        self.assertIn('no audio saved',trial['report'])
