import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot import bug_report, playtest

PASS='Zq7-telemetry-PASSPHRASE-91x'


class ScrubTests(unittest.TestCase):
    def test_scrub_removes_secrets_paths_and_emails(self):
        text=(f'passphrase {PASS} failed; Authorization: Bearer abc.def; token=xyz123 password: "hunter 2" '
              r'saved C:\Users\Chance\AppData\Local\SC-CoPilot\x.json and \\nas\share\f and /home/chance/x.log '
              'mail me@example.com key A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7 digest '+'a'*64+' ship ANVL_Hornet_F7CM_Mk2_Heartseeker\x07')
        out=bug_report.scrub(text,(PASS,),limit=2000)
        for leaked in (PASS,'abc.def','xyz123','hunter','Chance','nas','chance','me@example.com','A1b2C3d4E5f6'):
            self.assertNotIn(leaked,out)
        for kept in ('a'*64,'ANVL_Hornet_F7CM_Mk2_Heartseeker','<path>','<email>','token=<redacted>'):
            self.assertIn(kept,out)
        self.assertNotIn('\x07',out);self.assertEqual(bug_report.scrub('sent Bearer abc.def'),'sent Bearer <redacted>')
        self.assertEqual(bug_report.scrub('The game rejected the passphrase, or it was regenerated.'),'The game rejected the passphrase, or it was regenerated.')
        self.assertEqual(len(bug_report.scrub('x'*999)),bug_report.TEXT_LIMIT);self.assertEqual(bug_report.scrub(None),'')

    def test_known_secrets_skip_generic_names(self):
        with patch.dict(os.environ,{'USERNAME':'Chanceler','USER':'root','LOGNAME':''}),patch('getpass.getuser',return_value='admin'),patch('pathlib.Path.home',return_value=Path('/x/runner')):
            secrets=bug_report.known_secrets(PASS)
        self.assertIn(PASS,secrets);self.assertIn('Chanceler',secrets)
        for generic in ('root','admin','runner',''):self.assertNotIn(generic,secrets)

    def test_clean_values_drops_secret_and_situation_keys(self):
        values={'shield_pct':55.123456,'hull_pct':float('nan'),'ship_class':'AEGS_Gladius','warning_lights':['missile','hit'],
                'player_handle':'Chanceler','passphrase':PASS,'location_names':('Stanton','Hurston'),'contract_title':'Bounty',
                'armistice_zone':True,'crime_stat':2,'nested':{'a':1},'qt_fuel_pct':80}
        safe=bug_report.clean_values(values)
        self.assertEqual(safe,{'shield_pct':55.1235,'ship_class':'AEGS_Gladius','warning_lights':['missile','hit'],'qt_fuel_pct':80})
        full=bug_report.clean_values(values,situation=True)
        self.assertEqual(full['location_names'],['Stanton','Hurston']);self.assertTrue(full['armistice_zone'])
        self.assertNotIn('player_handle',full);self.assertNotIn('passphrase',full)

    def test_settings_summary_hides_text(self):
        s=bug_report.settings_summary({'ui_font_size':15,'speak':True,'whisper_path':r'C:\Users\x\model','model':'','telemetry_token':'t','rules':[1,2]})
        self.assertEqual(s,{'model':'<empty>','rules':'<2 entries>','speak':True,'ui_font_size':15,'whisper_path':'<set>'})


class RecorderTests(unittest.TestCase):
    def test_samples_once_a_second_and_bounded(self):
        r=bug_report.Recorder(limit=3,clock=lambda:100.0)
        self.assertTrue(r.sample({'shield_pct':90},10.0));self.assertFalse(r.sample({'shield_pct':89},10.5))
        for t in (11.0,12.0,13.0):r.sample({'shield_pct':t},t)
        r.status('Connected',9.0);r.status('Connected',9.5);r.status('Receiving frames',10.0)
        samples,statuses=r.export(now=14.0)
        self.assertEqual([s['values']['shield_pct'] for s in samples],[11.0,12.0,13.0]);self.assertEqual(samples[-1]['age_s'],1.0)
        self.assertEqual([s['status'] for s in statuses],['Connected','Receiving frames'])
        r.clear();self.assertEqual(r.export(),([],[]))

    def test_live_state_feeds_shared_recorder(self):
        from sc_copilot.live_telemetry import LiveState
        recorder=bug_report.Recorder()
        state=LiveState(recorder=recorder);state.update({'shield_pct':70.0,'contract_title':'Secret op'},now=5.0)
        state.clear('Telemetry stopped.')
        state=LiveState(recorder=recorder);state.update({'shield_pct':60.0},now=7.0)
        samples,statuses=recorder.export(now=8.0)
        self.assertEqual([s['values'] for s in samples],[{'shield_pct':70.0},{'shield_pct':60.0}])
        self.assertEqual([s['status'] for s in statuses],['Receiving frames','Telemetry stopped.','Receiving frames'])
        self.assertIsInstance(LiveState().recorder,bug_report.Recorder)


class BuildTests(unittest.TestCase):
    def test_build_render_save(self):
        recorder=bug_report.Recorder()
        recorder.status('Connected to game telemetry; waiting for frames.',1.0)
        recorder.sample({'shield_pct':40.0,'location_names':['Hurston'],'note':f'pass {PASS}'},2.0)
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'startup-error.log').write_text('Startup failure: OSError\n')
            report=bug_report.build(description=f'Gear failed. My passphrase is {PASS}. Log at C:\\Users\\Chance\\Game.log',step='P15',
                                    diagnostics={'app_version':'x','records':5,'bad':object()},recorder=recorder,live_status='Receiving frames',
                                    playtest_results={'P15':{'status':'fail','note':f'no gear {PASS}'},'ZZ':{'status':'pass','note':''}},
                                    settings={'ui_font_size':15},diagnostics_text='a\nb\n'+r'saved D:\Games\x.json',chat_text='my question',
                                    data_dir=d,extra={'last_telemetry_failure':'The game rejected the passphrase'},passphrase=PASS,now=3.0)
            body=bug_report.render(report,PASS)
            self.assertNotIn(PASS,body);self.assertNotIn('Chance',body);self.assertNotIn('Hurston',body);self.assertNotIn('my question',body)
            data=json.loads(body)
            self.assertEqual(data['kind'],'nexus-bug-report');self.assertEqual(data['playtest_step']['id'],'P15')
            self.assertEqual(data['playtest']['counts']['fail'],1);self.assertEqual(list(data['playtest']['results']),['P15'])
            self.assertEqual(data['telemetry']['recent_samples'][0]['values']['shield_pct'],40.0)
            self.assertFalse(data['telemetry']['location_and_contract_included'])
            self.assertEqual(data['diagnostics_pane'][-1],'saved <path>');self.assertEqual(data['command_deck'],'not included')
            self.assertEqual(data['startup_error'],'Startup failure: OSError');self.assertNotIn('bad',data['environment'])
            path=bug_report.save(body,Path(d)/'out'/bug_report.default_name())
            self.assertEqual(path.read_text(encoding='utf-8'),body)
            with self.assertRaises(FileExistsError):bug_report.save(body,path)
            self.assertEqual([p.name for p in path.parent.iterdir()],[path.name])
            with_chat=bug_report.build(chat_text='q1\nq2',include_chat=True,include_situation=True,recorder=recorder,now=3.0)
            self.assertEqual(with_chat['command_deck'],['q1','q2'])
            self.assertEqual(with_chat['telemetry']['recent_samples'][0]['values']['location_names'],['Hurston'])

    def test_render_refuses_leaks_and_trims_size(self):
        report=bug_report.build()
        report['description']='raw '+PASS
        with self.assertRaises(ValueError):bug_report.render(report,PASS)
        report['description']='';report['telemetry']['recent_samples']=[{'age_s':i,'values':{'k':'v'*90}} for i in range(20000)]
        body=bug_report.render(report);self.assertLessEqual(len(body.encode()),bug_report.BUNDLE_LIMIT)
        self.assertTrue(json.loads(body)['telemetry']['recent_samples'])


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class ReportWindowTests(unittest.TestCase):
    def test_header_button_dialog_and_playtest_link(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop,core
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d,patch.object(desktop,'DATA',Path(d)),patch.object(core,'DATA',Path(d)):
            w=desktop.Window()
            self.assertIs(w.live_state.recorder,w.bug_recorder)
            w.telemetry_passphrase=PASS;w.diagnostics.setPlainText('Connected with '+PASS);w.output.setPlainText('private chat')
            w.live_state.update({'shield_pct':33.0,'hull_pct':90.0})
            playtest.record(Path(d)/'playtest-results.json','P09','fail','shield tile off by 10')
            w.report_bug_button.click();dialog=w.bug_dialog
            preview=dialog.preview_box.toPlainText()
            self.assertNotIn(PASS,preview);self.assertNotIn('private chat',preview);self.assertIn('"shield_pct": 33.0',preview)
            self.assertIn('shield tile off by 10',preview)
            dialog.description.setPlainText('Shields wrong');dialog.include_chat.setChecked(True)
            saved=dialog.save(Path(d)/'report.json')
            text=saved.read_text(encoding='utf-8')
            self.assertNotIn(PASS,text);self.assertIn('private chat',text);self.assertIn('Shields wrong',text)
            self.assertIn('Saved report.json',dialog.result.text())
            self.assertIsNone(dialog.save(Path(d)/'report.json'));self.assertIn('already exists',dialog.result.text())
            desk=Path(d)/'Desktop';desk.mkdir()
            auto=dialog.save_default(Path(d),desk)
            self.assertEqual(auto.parent,(Path(d)/'reports').resolve());self.assertTrue((desk/auto.name).is_file())
            self.assertNotIn(PASS,(desk/auto.name).read_text(encoding='utf-8'));self.assertIn('to your Desktop',dialog.result.text())
            self.assertIsNotNone(dialog.save_default(Path(d)/'r2',Path(d)/'missing'));self.assertIn('Desktop copy not saved',dialog.result.text())
            dialog.close()
            checklist=w.open_playtest();self.assertEqual(checklist.current().id,'P01')
            checklist.steps.setCurrentRow(8);checklist.report()
            self.assertEqual(checklist.bug_dialog.step,'P09');self.assertIn('"id": "P09"',checklist.bug_dialog.preview_box.toPlainText())
            checklist.bug_dialog.close();checklist.close();w.close();app.processEvents()


if __name__=='__main__':
    unittest.main()
