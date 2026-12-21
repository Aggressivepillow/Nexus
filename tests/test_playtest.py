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
        for feature in ('Ctrl+G','/actions','confirm action','cancel action','travel watch','/trade-here','Missile warning','after-action','NO SIGNAL','Report bug','passphrase','Flight warnings',
                        # New since the 0.8.7 play-test (PRs 40 to 59).
                        'Kokoro','Personality pack','Comms effect','tell me a joke','Voice not sent','Voice timings','pre-flight','travel power','stop suggesting that','undo that',
                        'MFD','Flight sticks','blueprint','sell','ollama ps','Ctrl+L','Tools tab','idle','Export report','my home is'):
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

    def test_retest_after_fix_and_build_recorded(self):
        from sc_copilot.release import VERSION
        old={'P04':{'status':'fail','note':'nothing after wake','at':''},'P01':{'status':'pass','note':'','at':''},'P05':{'status':'fail','note':'x','at':''}}
        self.assertTrue(playtest.needs_retest('P04',old['P04']))           # fixed in 0.8.8, failed before builds were recorded
        self.assertFalse(playtest.needs_retest('P05',old['P05']))          # not in RETEST
        self.assertFalse(playtest.needs_retest('P04',{**old['P04'],'build':'0.8.8'}))
        self.assertTrue(playtest.needs_retest('P04',{**old['P04'],'build':'0.8.7'}))
        self.assertFalse(playtest.needs_retest('P04',{**old['P04'],'status':'pass'}))
        self.assertEqual(playtest.retests(old),['P04']);self.assertEqual(playtest.next_step(old).id,'P02')
        self.assertEqual(playtest.next_step(old,'P03').id,'P04')
        self.assertEqual(playtest.next_step(old,'P03',only={'P37','P38'}).id,'P37')
        summary=playtest.summary(old);self.assertIn('run again: P04',summary);self.assertNotIn('FAIL P04',summary);self.assertIn('FAIL P05',summary)
        results=playtest.record(self.path,'P04','pass','works now','2 voice answers: 1.4s to first spoken word')
        self.assertEqual(results['P04']['build'],VERSION);self.assertIn('1.4s',results['P04']['timing'])
        self.assertEqual(playtest.load(self.path),results)
        self.assertEqual(playtest.version_key('0.8.10'),(0,8,10));self.assertEqual(playtest.version_key('x1'),())
        self.path.write_text(json.dumps({'results':{'P04':{'status':'fail','build':'../etc','timing':'t\x00'*200}}}))
        row=playtest.load(self.path)['P04'];self.assertNotIn('build',row);self.assertLessEqual(len(row['timing']),playtest.TIMING_LIMIT);self.assertNotIn('\x00',row['timing'])

    def test_report_is_scrubbed_markdown(self):
        results={'P04':{'status':'fail','note':'old','at':''},
                 'P37':{'status':'fail','note':'said Aegis as A-E-G-I-S | passphrase Hunter2Secret at C:\\Users\\Bob\\x','at':'','build':'0.8.9','timing':'1 voice answer: 2.0s to first spoken word'},
                 'P41':{'status':'pass','note':'','at':'','build':'0.8.9'}}
        body=playtest.report(results,'Median wait 1.8s',secrets=('Hunter2Secret',))
        self.assertTrue(body.startswith('# Nexus play-test report'));self.assertNotIn('Hunter2Secret',body);self.assertNotIn('Bob',body)
        self.assertIn('## Failed',body);self.assertIn('**P37 Kokoro voice (Emma)**',body);self.assertNotIn('**P04',body)
        self.assertIn('| P04 | Spoken output | fail, re-test |',body);self.assertIn('| P41 | Always listening, no wake word | pass | 0.8.9 |',body)
        self.assertIn('## New: voice and personality',body);self.assertIn('Median wait 1.8s',body)
        for line in body.splitlines():
            if line.startswith('| P37'):self.assertEqual(line.count('|'),7)     # a '|' in a note cannot break the table
        self.assertTrue(playtest.report_name().endswith('.md'))

    def test_doc_matches_steps(self):
        doc=(Path(__file__).resolve().parent.parent/'docs'/'PLAYTEST.md').read_text(encoding='utf-8')
        self.assertEqual(doc,playtest.markdown(),'Regenerate with: python -m sc_copilot.playtest > docs/PLAYTEST.md')
        for step in playtest.STEPS:self.assertIn(f'| {step.id} | {step.title}'+(' (voice)' if step.voice else '')+' |',doc)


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

    def test_filter_voice_timing_and_export(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import voice_latency
        from sc_copilot.playtest_qt import PlaytestDialog
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);path=d/'playtest-results.json';desktop=d/'desktop';desktop.mkdir()
            path.write_text(json.dumps({'results':{k:{'status':'pass'} for k in playtest.IDS[:36] if k!='P04'}|{'P04':{'status':'fail','note':'old'}}}))
            dialog=PlaytestDialog(None,path,reports_dir=d/'reports',desktop=desktop)
            self.assertEqual(dialog.current().id,'P04')                       # an old fail that was fixed comes first
            self.assertTrue(dialog.steps.item(3).text().startswith('RETEST'));self.assertIn('run it again',dialog.title.text())
            dialog.filter.setCurrentIndex(2)                                   # new features only
            self.assertEqual(dialog.current().id,'P37');self.assertTrue(dialog.steps.item(0).isHidden());self.assertFalse(dialog.steps.item(36).isHidden())
            dialog.steps.setCurrentRow(playtest.IDS.index('P41'))
            self.assertIn('none yet',dialog.timing.text())
            clock=[100.0];voice_latency.HISTORY.clear()
            trace=voice_latency.Trace('open mic',clock=lambda:clock[0]);trace.marks['heard']=dialog.shown_at+0.5
            for step,at in (('speech_end',1.0),('transcribed',1.3),('first_text',1.9),('first_audio',2.4)):trace.marks[step]=dialog.shown_at+at
            trace.marks['done']=dialog.shown_at+5;voice_latency.HISTORY.append(trace)
            dialog.show_timing();self.assertIn('1.4s to first spoken word',dialog.timing.text())
            dialog.mark('pass');self.assertIn('1.4s',playtest.load(path)['P41']['timing']);self.assertEqual(dialog.current().id,'P42')
            dialog.filter.setCurrentIndex(1)                                   # still to do: P41 is done, so hidden
            self.assertTrue(dialog.steps.item(playtest.IDS.index('P41')).isHidden());self.assertFalse(dialog.steps.item(3).isHidden())
            saved=dialog.export();self.assertIsNotNone(saved,dialog.export_result.text())
            body=saved.read_text(encoding='utf-8');self.assertIn('| P41 |',body);self.assertIn('Voice timings this session',body)
            self.assertEqual(QApplication.clipboard().text(),body);self.assertTrue((desktop/saved.name).is_file())
            voice_latency.HISTORY.clear();dialog.close();app.processEvents()


if __name__=='__main__':
    unittest.main()
