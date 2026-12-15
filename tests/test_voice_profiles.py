import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.voice_profiles import save,load,names,delete,corrected,validate,MAX_PROFILES

class VoiceProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'test.sqlite'
        self.kb=Knowledge(self.path)

    def test_persistent_profiles_and_case_insensitive_names(self):
        save(self.kb,'Gameplay',['Gladius'],[('Gladys','Gladius')])
        reopened=Knowledge(self.path)
        self.assertEqual(names(reopened),('Gameplay',))
        self.assertEqual(load(reopened,'gameplay'),(('Gladius',),(('Gladys','Gladius'),)))
        save(reopened,'GAMEPLAY',['Orison'],[])
        self.assertEqual(names(reopened),('GAMEPLAY',))
        self.assertEqual(load(reopened,'gameplay'),(('Orison',),()))

    def test_delete_and_clear(self):
        save(self.kb,'One',[],[])
        save(self.kb,'Two',[],[])
        self.assertEqual(delete(self.kb,'one'),1)
        with self.assertRaises(ValueError):load(self.kb,'One')
        self.assertEqual(delete(self.kb),1)
        self.assertEqual(names(self.kb),())

    def test_literal_single_pass_whole_phrase(self):
        rules=(('Gladys','Gladius'),('Gladius','Arrow'),('New Babbage','Orison'))
        self.assertEqual(corrected('GLADYS, New Babbage and Gladysville.',rules),'Gladius, Orison and Gladysville.')
        self.assertEqual(corrected('Gladius',rules),'Arrow')
        self.assertEqual(corrected('Unchanged',()),'Unchanged')

    def test_limits_and_invalid_data(self):
        for terms,rules in [(['Gladius','gladius'],[]),([], [('one','ONE')]),([], [('bad','/clear')]),([], [('one','two'),('ONE','three')])]:
            with self.assertRaises(ValueError):validate(terms,rules)
        with self.assertRaises(ValueError):save(self.kb,'bad/name',[],[])
        for i in range(MAX_PROFILES):save(self.kb,'Profile '+str(i),[],[])
        with self.assertRaises(ValueError):save(self.kb,'Extra',[],[])
        save(self.kb,'Profile 0',['Orison'],[])
        self.assertEqual(load(self.kb,'Profile 0'),(('Orison',),()))
