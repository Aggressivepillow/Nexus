import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge,answer
from sc_copilot.gameplay import command
from sc_copilot.intelligence import preferences
from sc_copilot.operational_lessons import relevant

class Capture:
    def chat(self,messages):
        self.messages=messages
        return 'Synthetic answer'

class OperationalLessonTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'knowledge.sqlite'
        self.kb=Knowledge(self.path)

    def test_lifecycle_persistence(self):
        self.assertIn('#1 saved',command(self.kb,'/lesson-add mining | Check refinery costs'))
        self.kb=Knowledge(self.path)
        self.assertIn('Check refinery costs',command(self.kb,'/lessons mining'))
        self.assertIn('#1 saved',command(self.kb,'/lesson-edit 1 | mining | Check refinery queues'))
        self.assertNotIn('Check refinery costs',command(self.kb,'/lessons'))
        self.assertIn('deleted',command(self.kb,'/lesson-delete 1'))
        self.assertIn('None.',command(self.kb,'/lessons'))

    def test_opt_in_and_privacy(self):
        command(self.kb,'/lesson-add engineering | Verify coolant before departure')
        self.assertEqual(relevant(self.kb,'engineering',{}),[])
        self.assertEqual(relevant(self.kb,'engineering',{'memory':'on','private':'on'}),[])
        self.assertEqual(relevant(self.kb,'engineering',{'memory':'on'})[0]['topic'],'engineering')
        self.assertEqual(relevant(self.kb,'salvage',{'memory':'on'}),[])

    def test_prompt_integration(self):
        command(self.kb,'/lesson-add engineering | Unique coolant checklist')
        preferences(self.kb,'memory','on')
        capture=Capture()
        answer('How do I plan engineering checks?',self.kb,capture)
        self.assertIn('Unique coolant checklist',str(capture.messages))
        preferences(self.kb,'private','on')
        capture=Capture()
        answer('How do I plan engineering checks?',self.kb,capture)
        self.assertNotIn('Unique coolant checklist',str(capture.messages))

    def test_explicit_clear_and_validation(self):
        self.assertIn('Advisor input',command(self.kb,'/lesson-add invalid | note'))
        command(self.kb,'/lesson-add crew | Confirm stations')
        command(self.kb,'/lessons-clear')
        self.assertIn('Confirm stations',command(self.kb,'/lessons'))
        self.assertIn('Cleared 1',command(self.kb,'/lessons-clear confirm'))
        self.assertIn('None.',command(self.kb,'/lessons'))

    def test_bounded_retrieval(self):
        for i in range(5):
            command(self.kb,f'/lesson-add mining | Refinery note {i}')
        rows=relevant(self.kb,'mining',{'memory':'on'})
        self.assertEqual(len(rows),3)
        self.assertIn('note 4',rows[0]['note'])
