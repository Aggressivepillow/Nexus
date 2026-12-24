import unittest
from sc_copilot.clarify import spelled,vocabulary,suggestion,closest,ask,replace_word

WORDS=vocabulary(['Checkmate','Rustville','Railen','Pyro I','Port Olisar','Gatac Railen','Lorville'])

class ClarifyTests(unittest.TestCase):
    def test_nato_spelling(self):
        self.assertEqual(spelled('romeo alpha india lima'),'RAIL')
        self.assertEqual(spelled("It's spelled romeo alpha india lima echo november"),'RAILEN')
        self.assertEqual(spelled('x-ray ray zulu one'),None)   # 'ray' breaks the 80 percent rule
        self.assertEqual(spelled('alfa one two'),'A12')
        self.assertIsNone(spelled('turn on the lights'))
        self.assertIsNone(spelled('alpha'))
        self.assertIsNone(spelled('alpha '*30))

    def test_vocabulary_keeps_casing_and_drops_short_words(self):
        self.assertEqual(WORDS['checkmate'],'Checkmate')
        self.assertIn('pyro',WORDS)
        self.assertNotIn('i',WORDS)
        self.assertEqual(vocabulary([None,'x'*200,7]),{})

    def test_suggestion_only_for_near_misses(self):
        self.assertEqual(suggestion('take me to rustvile',WORDS),('rustvile','Rustville'))
        self.assertEqual(suggestion('fly to checkmat please',WORDS),('checkmat','Checkmate'))
        self.assertIsNone(suggestion('take me to Rustville',WORDS))
        self.assertIsNone(suggestion('what about the weather',WORDS))
        self.assertIsNone(suggestion('melvet',{}))

    def test_closest_and_replace(self):
        self.assertEqual(closest('RAIL',WORDS),['Railen'])
        self.assertEqual(closest('RUSTVILLE',WORDS),['Rustville'])
        self.assertEqual(closest('',WORDS),[])
        self.assertEqual(replace_word('Fly to Rustvile now','rustvile','Rustville'),'fly to Rustville now')

    def test_ask(self):
        question,corrected=ask('plot a route to rustvile',WORDS)
        self.assertIn('Did you mean Rustville?',question);self.assertEqual(corrected,'plot a route to Rustville')
        question,corrected=ask('melvet',WORDS)
        self.assertIn('say it again',question);self.assertNotIn('NATO',question);self.assertNotIn('romeo',question);self.assertIsNone(corrected)
        question,corrected=ask('start the  engines',WORDS,uncertain=True)
        self.assertIn('"start the engines"',question);self.assertEqual(corrected,'start the engines')

if __name__=='__main__':unittest.main()
