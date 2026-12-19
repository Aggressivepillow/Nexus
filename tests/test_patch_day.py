import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import patch_day as pd
from sc_copilot import starstrings as ss


def live_dir(root,build='sc-alpha-5.0.0',change='13468618'):
    live=Path(root)/'StarCitizen'/'LIVE';(live/'Bin64').mkdir(parents=True);(live/'Data.p4k').write_bytes(b'')
    (live/'build_manifest.id').write_text(json.dumps({'Data':{'Branch':build,'RequestedP4ChangeNum':change}}),encoding='utf-8')
    return live


def shader_tree(base):
    root=Path(base)/'Star Citizen'
    for name in ('sc-alpha-4.0.2','starcitizen_live_5.0'):
        (root/name/'shaders').mkdir(parents=True);(root/name/'shaders'/'a.bin').write_bytes(b'x'*2048)
    (root/'keep-me').mkdir();(root/'keep-me'/'notes.txt').write_text('mine')
    (root/'loose.txt').write_text('file')
    return root


class ShaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name)

    def test_root_requires_localappdata(self):
        self.assertIsNone(pd.shader_root({}))
        self.assertIsNone(pd.shader_root({'LOCALAPPDATA':str(self.base)}))
        root=shader_tree(self.base)
        self.assertEqual(pd.shader_root({'LOCALAPPDATA':str(self.base)}),root)

    def test_scan_lists_only_build_folders(self):
        root=shader_tree(self.base);found=pd.scan_shaders(root)
        self.assertEqual([f['name'] for f in found],['sc-alpha-4.0.2','starcitizen_live_5.0'])
        self.assertEqual(sum(f['bytes'] for f in found),4096)
        self.assertIn('2 build folder(s), 4.0 KB in 2 file(s)',pd.shader_summary(found))
        self.assertEqual(pd.shader_summary([]),'Shader cache: nothing to clear.')
        self.assertEqual(pd.scan_shaders(None),[])

    def test_clear_removes_only_validated_children(self):
        root=shader_tree(self.base);outside=self.base/'sc-alpha-outside';outside.mkdir()
        report=pd.clear_shaders(root,['sc-alpha-4.0.2','starcitizen_live_5.0','keep-me','../sc-alpha-outside','loose.txt',7])
        self.assertIn('cleared 2 build folder(s)',report);self.assertIn('4 entry(ies) skipped',report)
        self.assertFalse((root/'sc-alpha-4.0.2').exists());self.assertTrue((root/'keep-me'/'notes.txt').exists())
        self.assertTrue((root/'loose.txt').exists());self.assertTrue(outside.exists())
        self.assertIn('not found',pd.clear_shaders(None,['sc-alpha-1']))

    @unittest.skipIf(os.name=='nt','n/a on this platform: symlink creation needs privileges on Windows')
    def test_links_are_never_followed_or_removed(self):
        root=shader_tree(self.base);victim=self.base/'victim';victim.mkdir();(victim/'data').write_text('keep')
        os.symlink(victim,root/'sc-alpha-link')
        self.assertNotIn('sc-alpha-link',[f['name'] for f in pd.scan_shaders(root)])
        self.assertIn('1 entry(ies) skipped',pd.clear_shaders(root,['sc-alpha-link']))
        self.assertTrue((victim/'data').exists())
        link_root=self.base/'linked';os.symlink(root,link_root)
        self.assertIn('link',pd.clear_shaders(link_root,['sc-alpha-4.0.2']));self.assertTrue((root/'sc-alpha-4.0.2').exists())

    def test_failed_delete_is_reported(self):
        root=shader_tree(self.base)
        def fake(path,onexc):onexc(os.unlink,str(path),PermissionError())
        with patch.object(pd.shutil,'rmtree',fake):report=pd.clear_shaders(root,['sc-alpha-4.0.2'])
        self.assertIn('could not be fully removed',report);self.assertIn('close Star Citizen',report)

    def test_human(self):
        self.assertEqual(pd.human(10),'10 bytes');self.assertEqual(pd.human(3*1024**3),'3.0 GB')


class BuildAndRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name)
        self.data=self.base/'nexus';self.live=live_dir(self.base/'games');ss.set_option(self.data,'game_dir',str(self.live))

    def test_state_is_bounded_and_filtered(self):
        self.assertEqual(pd.load_state(self.data),{})
        (self.data/pd.STATE_NAME).write_text('[1]');self.assertEqual(pd.load_state(self.data),{})
        pd.save_state(self.data,{'build':'b','last_run':5,'other':'x'});self.assertEqual(pd.load_state(self.data),{'build':'b','last_run':5})

    def test_new_build_records_first_sighting_silently(self):
        self.assertEqual(pd.new_build(self.data),'')
        self.assertEqual(pd.load_state(self.data)['build'],'sc-alpha-5.0.0_13468618')
        self.assertEqual(pd.new_build(self.data),'')
        (self.live/'build_manifest.id').write_text(json.dumps({'Data':{'Branch':'sc-alpha-5.0.1','RequestedP4ChangeNum':'13500000'}}))
        self.assertEqual(pd.new_build(self.data),'sc-alpha-5.0.1_13500000')
        pd.mark_done(self.data,'sc-alpha-5.0.1_13500000',now=100)
        self.assertEqual(pd.new_build(self.data),'');self.assertEqual(pd.load_state(self.data)['last_run'],100)

    def test_plan_reads_only(self):
        shader_tree(self.base/'local')
        text,root,found,installed=pd.plan(self.data,env={'LOCALAPPDATA':str(self.base/'local')})
        self.assertIn('Game build: sc-alpha-5.0.0_13468618.',text);self.assertIn('2 build folder(s)',text)
        self.assertIn('not installed through Nexus',text);self.assertFalse(installed);self.assertEqual(len(found),2)
        self.assertTrue((root/'sc-alpha-4.0.2').exists())
        text,root,found,_=pd.plan(self.data,env={})
        self.assertIsNone(root);self.assertIn('not found',text)

    def test_run_all_steps_in_order_and_continue_after_failure(self):
        root=shader_tree(self.base/'local');lines=[];calls=[]
        def install(d):calls.append('starstrings');raise OSError('boom')
        def acquire(kb,report):calls.append(('knowledge',kb));report('[1/3] ships: downloading…');return 'Knowledge acquisition: done.\n3 categories.'
        out=pd.run(self.data,['knowledge','starstrings','shaders'],root=root,names=['sc-alpha-4.0.2'],kb='KB',
                   progress=lines.append,install=install,acquire=acquire)
        self.assertEqual(calls,['starstrings',('knowledge','KB')])
        self.assertLess(out.index('Shader cache'),out.index('StarStrings update failed (OSError)'))
        self.assertIn('Knowledge acquisition: done.',out);self.assertIn('[1/3] ships: downloading…',lines)
        self.assertTrue(out.endswith('Patch-day helper finished.'));self.assertFalse((root/'sc-alpha-4.0.2').exists())
        self.assertEqual(pd.load_state(self.data)['build'],'sc-alpha-5.0.0_13468618')

    def test_run_without_steps_or_kb(self):
        self.assertEqual(pd.run(self.data,[]),'Patch-day helper: no steps selected.')
        out=pd.run(self.data,['knowledge'])
        self.assertIn('not refreshed',out)
        out=pd.run(self.data,['knowledge'],kb='KB',acquire=lambda kb,r:'Operation failed: URLError')
        self.assertIn('No knowledge was changed',out)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        from PySide6.QtWidgets import QPlainTextEdit
        from sc_copilot import patch_day_qt
        self.qt=patch_day_qt
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.data=Path(tmp.name)/'nexus'
        p=patch.object(patch_day_qt,'DATA',self.data);p.start();self.addCleanup(p.stop)
        class W:
            closing=False;kb='KB'
            def __init__(s):s.diagnostics=QPlainTextEdit();s.output=QPlainTextEdit();s.jobs=[]
            def run_job(s,op,cb,progress=None,label=None):s.jobs.append(label);cb(op(progress));return True
        self.w=W()

    def fake_dialog(self,steps,found=({'name':'sc-alpha-1','bytes':1,'files':1,'complete':True},),accept=True):
        from PySide6.QtWidgets import QDialog
        class D:
            def __init__(d,w):d.root='ROOT';d.found=list(found)
            def exec(d):return QDialog.DialogCode.Accepted if accept else QDialog.DialogCode.Rejected
            def steps(d):return list(steps)
        return D

    def test_real_dialog_defaults(self):
        with patch.object(self.qt.patch_day,'plan',return_value=('Plan.',None,[],True)):d=self.qt.Dialog(None)
        self.assertFalse(d.shaders.isEnabled());self.assertTrue(d.starstrings.isChecked());self.assertEqual(d.steps(),['starstrings','knowledge'])
        d.deleteLater()

    def test_delete_needs_separate_yes(self):
        with patch.object(self.qt.patch_day,'run',return_value='done') as run:
            self.assertTrue(self.qt.open_helper(self.w,self.fake_dialog(['shaders','knowledge']),confirm=lambda w,f:False))
        self.assertEqual(run.call_args.args[1],['knowledge']);self.assertEqual(self.w.jobs,['Patch-day helper'])
        with patch.object(self.qt.patch_day,'run',return_value='done') as run:
            self.assertFalse(self.qt.open_helper(self.w,self.fake_dialog(['shaders']),confirm=lambda w,f:False))
        run.assert_not_called();self.assertIn('nothing deleted',self.w.diagnostics.toPlainText())
        with patch.object(self.qt.patch_day,'run',return_value='done') as run:
            self.qt.open_helper(self.w,self.fake_dialog(['shaders']),confirm=lambda w,f:True)
        self.assertEqual(run.call_args.kwargs['names'],['sc-alpha-1']);self.assertEqual(run.call_args.kwargs['kb'],'KB')

    def test_cancel_runs_nothing(self):
        with patch.object(self.qt.patch_day,'run') as run:
            self.assertFalse(self.qt.open_helper(self.w,self.fake_dialog(['knowledge'],accept=False)))
            self.assertFalse(self.qt.open_helper(self.w,self.fake_dialog([])))
        run.assert_not_called()

    def test_new_build_notice(self):
        with patch.object(self.qt.QTimer,'singleShot') as timer:check=self.qt.schedule_notice(self.w)
        timer.assert_called_once()
        with patch.object(self.qt.patch_day,'new_build',return_value='sc-alpha-5.0.1_1'):check()
        self.assertIn('New Star Citizen build detected (sc-alpha-5.0.1_1)',self.w.output.toPlainText())
        self.w.output.clear()
        with patch.object(self.qt.patch_day,'new_build',return_value=''):check()
        self.assertEqual(self.w.output.toPlainText(),'')


if __name__=='__main__':unittest.main()
