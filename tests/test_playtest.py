import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from sc_copilot import playtest


class PlaytestTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'playtest-results.json'

    def tearDown(self):
        self.temp.cleanup()

    def test_steps_are_unique_ordered_and_complete(self):
        self.assertEqual(len(playtest.IDS),len(set(playtest.IDS)))
        self.assertEqual(list(playtest.IDS),[f'P{i:02d}' for i in range(1,len(playtest.STEPS)+1)])
        for step in playtest.STEPS:
            self.assertTrue(step.title and step.do and step.expect and step.phase,step.id)
        text=' '.join(s.do+' '+s.expect for s in playtest.STEPS)
        # The walk covers each live feature at least once.
        for feature in ('Ctrl+G','/actions','confirm action','cancel action','travel watch','/trade-here','Missile warning','after-action','NO SIGNAL','Report bug','passphrase','Flight warnings'):
            self.assertIn(feature.lower(),text.lower(),feature)
        # Phases are contiguous so the doc and window group them once each.
        phases=[s.phase for s in playtest.STEPS];seen=[]
        for p in phases:
            if not seen or seen[-1]!=p:self.assertNotIn(p,seen);seen.append(p)

    def test_record_load_and_summary(self):
        self.assertEqual(playtest.load(self.path),{})
        self.assertEqual(playtest.next_step({}).id,'P01')
        playtest.record(self.path,'P01','pass','fine')
        results=playtest.record(self.path,'P02','fail','glance\x00 view lost\n'+'x'*900)
        self.assertEqual(results['P01']['status'],'pass');self.assertEqual(results['P02']['status'],'fail')
        self.assertNotIn('\x00',results['P02']['note']);self.assertLessEqual(len(results['P02']['note']),playtest.NOTE_LIMIT)
        self.assertEqual(playtest.load(self.path),results)
        self.assertEqual(playtest.counts(results)['not_run'],len(playtest.STEPS)-2)
        summary=playtest.summary(results)
        self.assertIn('1 pass, 1 fail',summary);self.assertIn('FAIL P02 Glance view',summary);self.assertIn('Next: P03',summary)
        self.assertEqual(playtest.next_step(results,'P02').id,'P03')
        results=playtest.record(self.path,'P02','not_run')
        self.assertNotIn('P02',results);self.assertEqual(playtest.next_step(results,'P05').id,'P06')
        self.assertEqual(json.loads(self.path.read_text())['app_version'],__import__('sc_copilot.release',fromlist=['VERSION']).VERSION)
        playtest.reset(self.path);self.assertFalse(self.path.exists())

    def test_next_step_wraps_and_finishes(self):
        results={i:{'status':'pass','note':'','at':''} for i in playtest.IDS[1:]}
        self.assertEqual(playtest.next_step(results,'P10').id,'P01')
        results['P01']={'status':'skip','note':'','at':''}
        self.assertIsNone(playtest.next_step(results));self.assertIn('Every step has a result',playtest.summary(results))

    def test_rejects_bad_input_and_ignores_bad_files(self):
        with self.assertRaises(ValueError):playtest.record(self.path,'P99','pass')
        with self.assertRaises(ValueError):playtest.record(self.path,'P01','maybe')
        self.path.write_text('not json');self.assertEqual(playtest.load(self.path),{})
        self.path.write_text(json.dumps({'results':{'P01':{'status':'pass','note':5},'P02':{'status':'nope'},'ZZ':{'status':'pass'},'P03':'x'}}))
        self.assertEqual(playtest.load(self.path),{'P01':{'status':'pass','note':'','at':''}})
        self.path.write_text(json.dumps([1,2]));self.assertEqual(playtest.load(self.path),{})
        self.path.write_bytes(b' '*(playtest.FILE_LIMIT+1));self.assertEqual(playtest.load(self.path),{})

    def test_doc_matches_steps(self):
        doc=(Path(__file__).resolve().parent.parent/'docs'/'PLAYTEST.md').read_text(encoding='utf-8')
        self.assertEqual(doc,playtest.markdown(),'Regenerate with: python -m sc_copilot.playtest > docs/PLAYTEST.md')
        for step in playtest.STEPS:self.assertIn(f'| {step.id} | {step.title} |',doc)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class PlaytestWindowTests(unittest.TestCase):
    def test_mark_advances_and_persists(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot.playtest_qt import PlaytestDialog
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'playtest-results.json'
            playtest.record(path,'P01','pass')
            dialog=PlaytestDialog(None,path)
            self.assertEqual(dialog.steps.count(),len(playtest.STEPS))
            self.assertEqual(dialog.current().id,'P02')          # opens on the first step without a result
            self.assertTrue(dialog.steps.item(0).text().startswith('PASS'))
            dialog.note.setText('tiles did not grow');dialog.mark('fail')
            self.assertEqual(dialog.current().id,'P03');self.assertIn('Report bug',dialog.summary.text())
            self.assertEqual(playtest.load(path)['P02'],{**playtest.load(path)['P02'],'status':'fail','note':'tiles did not grow'})
            self.assertTrue(dialog.steps.item(1).text().startswith('FAIL'))
            dialog.steps.setCurrentRow(1);self.assertEqual(dialog.note.text(),'tiles did not grow')
            self.assertIn('Ctrl+G',dialog.do.text())
            dialog.mark('not_run');self.assertEqual(dialog.current().id,'P02');self.assertNotIn('P02',playtest.load(path))
            dialog.reset(confirm=False);self.assertEqual(playtest.load(path),{});self.assertEqual(dialog.current().id,'P01')
            dialog.close();app.processEvents()


if __name__=='__main__':
    unittest.main()
