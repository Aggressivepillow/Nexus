import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.profession_workflow import WORKFLOWS,requirements,guide,review
from sc_copilot.gameplay import command
from sc_copilot.mission_economy import profession
from sc_copilot.activity_history import ACTIVITIES

class ProfessionWorkflowTests(unittest.TestCase):
    def test_all_workflows_have_four_phases_and_seven_checks(self):
        self.assertEqual(len(WORKFLOWS),17)
        for job in WORKFLOWS:
            with self.subTest(job=job):
                self.assertEqual(len(requirements(job)),7)
                self.assertIn(job,ACTIVITIES)
                for phase in ('Preflight','Execution','Completion','Debrief'):
                    self.assertIn(phase+':',guide(job))
    def test_unavailable_or_unknown_never_ready(self):
        obj={'profession':'base building','patch':'v1','checks':{}}
        self.assertIn('UNRESOLVED',review(obj))
        obj['checks']['availability']='blocked'
        self.assertIn('BLOCKED',review(obj))
        self.assertIn('Do not assume availability',review(obj))
    def test_confirmed_and_partial_checklists(self):
        obj={'profession':'mining','patch':'v1','checks':{k:'confirmed' for k in requirements('mining')}}
        self.assertIn('PLAYER CHECKLIST COMPLETE',review(obj))
        self.assertIn('not live eligibility',review(obj))
        del obj['checks']['processing']
        self.assertIn('UNRESOLVED',review(obj))
    def test_invalid_input(self):
        for patch,checks in [('unknown',{}),('v1',{'availability':True}),('v1',{'unexpected':'confirmed'})]:
            with self.assertRaises(ValueError):review({'profession':'medical','patch':patch,'checks':checks})
    def test_native_commands_and_ship_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            kb=Knowledge(Path(temp)/'db.sqlite')
            with kb.connect() as db:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Test',json.dumps({'name':'Test','version':'v1'}),'fixture','v1'))
            self.assertIn('seasonal events',command(kb,'/profession-workflow'))
            self.assertIn('Preflight:',command(kb,'/profession-workflow engineering'))
            self.assertIn('UNRESOLVED',command(kb,'/profession-check '+json.dumps({'profession':'insurance','patch':'v1','checks':{}})))
            for job in WORKFLOWS:
                self.assertIn('Stock snapshot',profession(kb,job,'Test'))

    def test_advanced_guidance_and_read_only_routing(self):
        from sc_copilot.profession_workflow import ADVANCED
        from sc_copilot.intelligence import route_question
        from sc_copilot.gameplay_guides import report
        self.assertEqual(set(ADVANCED),{'mining','salvage','hauling','trade','bounty','medical','exploration','engineering'})
        for job in ADVANCED:
            for section in ('Advanced preparation:','Operating decision:','Contingency:','Related local advisors:'):
                self.assertIn(section,guide(job))
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            self.assertIn('Operating decision:',route_question(kb,'give me a workflow for mining',{}))
            self.assertIsNone(route_question(kb,'workflow for unknown profession',{}))
        self.assertIn('/craft-plan',report('crafting'))
        self.assertIn('Beginner-Guides',report('mining'))
