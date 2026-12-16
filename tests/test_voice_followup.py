import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge,answer
from sc_copilot.voice_followup import reference,question_allowed
from sc_copilot.intelligence import preferences

class VoiceFollowupTests(unittest.TestCase):
    def test_single_explicit_ship_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            with kb.connect() as db:
                for name in ('Prospector','Vulture'):
                    db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',name,json.dumps({'name':name,'description':'mining head'}),'fixture','v1'))
            question='What mining head should I use?'
            self.assertEqual(reference(kb,'Is the Prospector good for mining?',question),'Prospector')
            self.assertIsNone(reference(kb,'Which is better, Prospector or Vulture?',question))
            self.assertIsNone(reference(kb,'Which ship is best?',question))
            self.assertIsNone(reference(kb,'Is the Prospector good for mining?','What mining head should I use on Vulture?'))
            self.assertFalse(question_allowed('toggle landing gear'))
            self.assertFalse(question_allowed('report hull 20 percent'))
            self.assertFalse(question_allowed(question,['uncertain']))
            result=answer(question,kb,None,voice_followup=True,voice_reference='Prospector')
            self.assertIn('Follow-up reference: Prospector',result)
            self.assertNotIn('Vulture',result)
            preferences(kb,'private','on')
            self.assertNotIn('Follow-up reference:',answer(question,kb,None,voice_followup=True,voice_reference='Prospector'))
