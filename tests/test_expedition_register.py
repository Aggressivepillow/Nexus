import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.expedition_register import save,show,advance
from sc_copilot.scenario_templates import example
from sc_copilot.intelligence import route_question
from sc_copilot.model_diagnostics import evaluate_pipeline


class ExpeditionRegisterTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'kb.sqlite')

    def create(self):
        obj=json.loads(example('/expedition-plan'))
        save(self.kb,'Trip','Example B',obj)
        return obj

    def test_saved_progress_and_reopen(self):
        self.create()
        with self.assertRaises(ValueError):advance(self.kb,'Trip','confirm',1)
        advance(self.kb,'Trip','start')
        with self.assertRaises(ValueError):advance(self.kb,'Trip','confirm',2)
        self.assertIn('completed, 1/1',advance(self.kb,'Trip','confirm',1))
        with self.assertRaises(ValueError):advance(self.kb,'Trip','confirm',1)
        reopened=Knowledge(self.kb.path)
        self.assertIn('completed | 1/1',show(reopened,'Trip'))

    def test_replan_completed_prerequisites_and_actual_resources(self):
        obj={'start':'A','destinations':['C'],'minutes':20,'capacity':10,'fuel':10,'reserve':2,
             'legs':[['A','B',2,2],['B','C',2,2]],'refuel':{},
             'tasks':[{'name':'Survey','location':'A','minutes':1,'fuel':1,'deadline':5,'net':100,'requires':[],'confirmed':True},
                      {'name':'Delivery','location':'B','minutes':1,'fuel':0,'deadline':12,'net':200,'requires':['Survey'],'confirmed':True}]}
        save(self.kb,'Continuation','C',obj)
        query='/expedition-replan Continuation | A | 3 | 9 | '
        self.assertIn('requires an active',command(self.kb,query+'{}'))
        advance(self.kb,'Continuation','start')
        advance(self.kb,'Continuation','confirm',1)
        before=show(self.kb,'Continuation')
        report=command(self.kb,query+'{}')
        for phrase in ('remaining budget 17 min','Completed objectives excluded from remaining earnings and prerequisites: Survey','C: 5 min | net 200 aUEC','Complete Delivery','arrival fuel 5 ticks'):
            self.assertIn(phrase,report)
        self.assertNotIn('Complete Survey',report)
        self.assertIn('C: no feasible route',command(self.kb,query+'{"closed_legs":[["B","C"]]}'))
        self.assertIn('Cancelled objectives: Delivery',command(self.kb,query+'{"cancelled_tasks":["Delivery"]}'))
        self.assertIn('Unknown or duplicate cancelled_tasks',command(self.kb,query+'{"cancelled_tasks":["Survey"]}'))
        self.assertIn('Expired objectives: Delivery',command(self.kb,query.replace(' | 3 |',' | 12 |')+'{}'))
        self.assertEqual(before,show(self.kb,'Continuation'))

    def test_duplicate_and_active_removal(self):
        obj=self.create()
        with self.assertRaises(ValueError):save(self.kb,'trip','Example B',obj)
        advance(self.kb,'Trip','start')
        self.assertIn('Abandon',command(self.kb,'/expedition-remove Trip'))
        advance(self.kb,'Trip','abandon')
        self.assertIn('removed',command(self.kb,'/expedition-remove Trip'))

    def test_readonly_conversation(self):
        self.create()
        self.assertIn('Trip',route_question(self.kb,'Show my expeditions',{}))
        self.assertIn('planned',route_question(self.kb,'Review saved expedition Trip',{}))
        self.assertIsNone(route_question(self.kb,'Start saved expedition Trip',{}))

    def test_pipeline_patch_evidence_and_privacy(self):
        class Fake:
            def chat(self,messages):
                text=messages[-1]['content']
                if 'exact observed-build filter: fixture.10002' in text:
                    assert 'fixture.10001' not in text and '42' in text
                    return '42 [1]'
                if 'exact observed-build filter: fixture.10001' in text:
                    assert 'fixture.10002' not in text and '99' in text
                    return '99 [1]'
                assert 'No matching records' in text
                return 'UNKNOWN'
        report=evaluate_pipeline(Fake())
        self.assertEqual(report['passed'],3)
        self.assertEqual(report['retained_conversation_rows'],0)


    def test_reconciliation_mismatched_version_stops_before_fetch(self):
        from sc_copilot.reconciliation import export
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Example',json.dumps({'name':'Example','uuid':'one','version':'v1'}),'fixture','v2'))
        target=self.kb.path.parent/'proposal.json'
        def forbidden(*args):self.fail('Invalid local version must block upstream fetch.')
        with self.assertRaisesRegex(ValueError,'version metadata'):
            export(self.kb,['ships'],'v2',target,fetcher=forbidden)
        self.assertFalse(target.exists())


    def test_active_expedition_reminders_clear_on_completion(self):
        from sc_copilot.expedition_register import notices
        self.create()
        self.assertEqual(notices(self.kb),{})
        advance(self.kb,'Trip','start')
        first=notices(self.kb)
        self.assertEqual(first,notices(self.kb))
        self.assertIn('pending step 1',next(iter(first.values())))
        advance(self.kb,'Trip','confirm',1)
        self.assertEqual(notices(self.kb),{})
