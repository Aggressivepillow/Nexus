import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.intelligence import preferences
from sc_copilot.exploration import survey_notices
from sc_copilot.completion import local_notices


class ExplorationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.kb=Knowledge(Path(tmp.name)/'knowledge.sqlite')
        self.insert('Parent','v1')
        self.insert('Child','v1','Parent',True)
        self.insert('Unknown resources','v1','Parent')
        self.insert('Other patch','v2','Parent',False)

    def insert(self,name,version,parent=None,resources=None):
        data={'name':name,'version':version}
        if parent is not None:data['parent']={'name':parent}
        if resources is not None:data['has_resources']=resources
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',
                       ('locations',name,json.dumps(data),'fixture',version))

    def test_version_scoped_leads(self):
        result=command(self.kb,'/exploration-leads v1 | Parent')
        self.assertIn('Child | resources flag: yes',result)
        self.assertIn('Unknown resources | resources flag: unknown',result)
        self.assertNotIn('Other patch',result)
        self.assertIn('no fallback',command(self.kb,'/exploration-leads v2 | Parent'))
        self.assertIn('Advisor input',command(self.kb,'/exploration-leads Unknown | Parent'))

    def test_ambiguous_location(self):
        self.insert('Parent','v1')
        self.assertIn('ambiguous',command(self.kb,'/exploration-leads v1 | Parent'))
        self.assertIn('ambiguous',command(self.kb,'/survey-add v1 | Parent | scout'))

    def test_survey_lifecycle_persists(self):
        self.assertIn('Survey #1 planned',command(self.kb,'/survey-add v1 | Child | scout'))
        self.assertIn('identical open survey',command(self.kb,'/survey-add v1 | Child | scout'))
        self.assertIn('invalid state transition',command(self.kb,'/survey-state 1 | reviewed | premature'))
        self.assertIn('marked visited',command(self.kb,'/survey-state 1 | visited | observation'))
        self.assertIn('marked reviewed',command(self.kb,'/survey-state 1 | reviewed | confirmed manually'))
        reopened=Knowledge(self.kb.path)
        board=command(reopened,'/survey-board')
        self.assertIn('Child [v1] | reviewed',board)
        self.assertIn('confirmed manually',board)
        self.assertIn('invalid state transition',command(reopened,'/survey-state 1 | abandoned | retry'))

    def test_survey_reminders_are_goal_sensitive(self):
        command(self.kb,'/survey-add v1 | Child | scout')
        preferences(self.kb,'goal','mining')
        preferences(self.kb,'location','Child')
        self.assertEqual(survey_notices(self.kb,preferences(self.kb)),{})
        preferences(self.kb,'goal','exploration')
        notices=local_notices(self.kb)
        self.assertEqual(len([k for k in notices if k.startswith('survey:')]),1)
        self.assertEqual(notices,local_notices(self.kb))
        preferences(self.kb,'location','Parent')
        self.assertEqual(survey_notices(self.kb,preferences(self.kb)),{})
        command(self.kb,'/survey-state 1 | visited | observation')
        self.assertIn('Review and record',str(local_notices(self.kb)))
        command(self.kb,'/survey-state 1 | reviewed | complete')
        self.assertEqual(survey_notices(self.kb,preferences(self.kb)),{})

    def test_next_steps_do_not_infer_live_state(self):
        preferences(self.kb,'goal','exploration')
        command(self.kb,'/survey-add v1 | Child | scout')
        result=command(self.kb,'/next-steps')
        self.assertIn('declared context only',result)
        self.assertIn('No active mission recorded locally',result)
        self.assertIn('Review survey #1',result)
        self.assertIn('Confirm snapshot relevance',result)
        self.assertIn('neither is automatically detected',result)

    def test_expanded_training_topics(self):
        for topic in ('scanning survey','racing','data running','base building','towing'):
            result=command(self.kb,'/training '+topic)
            self.assertIn('not patch-verified',result)
            self.assertNotIn('Advisor input',result)
        self.assertIn('/survey-state',command(self.kb,'/training exploration'))

    def test_invalid_commands_do_not_create_records(self):
        for q in ('/survey-add v2 | Child | scout','/survey-add v1 | Child | ',
                  '/survey-state 0 | visited | note','/survey-board unwanted',
                  '/exploration-leads v1','/next-steps unexpected'):
            self.assertIn('Advisor input',command(self.kb,q))
        self.assertIn('No surveys recorded',command(self.kb,'/survey-board'))


if __name__=='__main__':unittest.main()
