import hashlib
import importlib.util
import io
import os
import json
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest.mock import patch
from sc_copilot import starstrings as ss

INI=('\ufeff'+''.join(f'key_{i:05d}=Value number {i} with some padding text\n' for i in range(8000))+'Frontend_PU_Version,P=Alpha 5.0 | MrKraken\n').encode('utf-8')
SHA40='5fedd3bbc5609d8fda20f8d1b4a4201530beef35'


def make_zip(ini=INI,name='Data/Localization/english/global.ini',extra=()):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('USER.cfg','g_language = english\n');z.writestr(name,ini)
        for n,d in extra:z.writestr(n,d)
    return buf.getvalue()


def release_json(blob,digest=True,url='https://github.com/MrKraken/StarStrings/releases/download/latest/StarStrings-LIVE.zip',name='SC LIVE Build (release-2026-12-19-5fedd3b)'):
    asset={'name':ss.ASSET,'size':len(blob),'browser_download_url':url}
    if digest:asset['digest']='sha256:'+hashlib.sha256(blob).hexdigest()
    return {'name':name,'tag_name':'latest','draft':False,'prerelease':False,'published_at':'2026-12-19T01:06:00Z',
            'body':f'Automated release from commit {SHA40}.\nIncludes USER.cfg','assets':[{'name':'other.zip','size':1,'browser_download_url':url},asset]}


class Opener:
    """Fake urllib opener: maps URL -> bytes or an Exception; records requests."""
    def __init__(self,routes):self.routes=routes;self.urls=[]
    def open(self,req,timeout=None):
        self.urls.append(req.full_url);r=self.routes[req.full_url]
        if isinstance(r,Exception):raise r
        return io.BytesIO(r)


def live_dir(root,cfg=None):
    live=Path(root)/'StarCitizen'/'LIVE';(live/'Bin64').mkdir(parents=True);(live/'Bin64'/'StarCitizen.exe').write_bytes(b'MZ')
    if cfg is not None:(live/'user.cfg').write_bytes(cfg)
    return live


def routes(blob,rel=None,readme=b'### for **Star Citizen [Build: sc-alpha-5.0.0_live_13468618]**'):
    rel=rel or release_json(blob)
    return {ss.RELEASE_API:json.dumps(rel).encode(),rel['assets'][1]['browser_download_url']:blob,ss.README_AT.format(commit=SHA40):readme}


class LanguageLineTests(unittest.TestCase):
    def test_adds_line_and_keeps_others(self):
        text,change=ss.ensure_language('r_DisplayInfo = 1\r\nsys_spec = 3')
        self.assertEqual(change,'added');self.assertEqual(text,'r_DisplayInfo = 1\r\nsys_spec = 3\r\ng_language = english\r\n')

    def test_empty_file(self):
        self.assertEqual(ss.ensure_language(''),('g_language = english\n','added'))

    def test_already_english_is_untouched(self):
        src='-- my tweaks\nG_LANGUAGE=English\nr_vsync=0\n'
        self.assertEqual(ss.ensure_language(src),(src,'unchanged'))

    def test_other_language_replaced_in_place(self):
        text,change=ss.ensure_language('a=1\ng_language = german\nb=2\n')
        self.assertEqual(change,'updated:german');self.assertEqual(text,'a=1\ng_language = english\nb=2\n')

    def test_duplicates_collapse_and_comments_ignored(self):
        text,change=ss.ensure_language('-- g_language = french\ng_language = english\ng_language = english\n')
        self.assertEqual(change,'updated:duplicate');self.assertEqual(text.count('\ng_language'),1);self.assertIn('-- g_language = french',text)


class PackageTests(unittest.TestCase):
    def test_extract_reads_only_expected_member(self):
        ini,build=ss.extract(make_zip(extra=[('../evil.txt',b'x'),('readme.md',b'Star Citizen [Build: sc-alpha-5.0.0_live_13468618]')]))
        self.assertEqual(ini,INI);self.assertEqual(build,'sc-alpha-5.0.0_live_13468618')

    def test_extract_rejects_bad_packages(self):
        for blob in (b'not a zip',make_zip(name='Data/other.ini'),make_zip(ini=b'tiny=1\n'),make_zip(ini=b'\x00'*300000),make_zip(ini=b'x'*300000)):
            with self.assertRaises(ValueError):ss.extract(blob)

    def test_parse_release_validates(self):
        blob=make_zip();rel=ss.parse_release(release_json(blob))
        self.assertEqual(rel['sha256'],hashlib.sha256(blob).hexdigest());self.assertEqual(rel['commit'],SHA40)
        for bad in (release_json(blob,url='https://evil.example/x.zip'),release_json(blob,url='http://github.com/x.zip'),
                    {**release_json(blob),'prerelease':True},{**release_json(blob),'assets':[]},
                    release_json(blob,url='https://user@github.com/x.zip')):
            with self.assertRaises(ValueError):ss.parse_release(bad)

    def test_download_follows_only_github_redirects_and_checks_hash(self):
        blob=make_zip();rel=ss.parse_release(release_json(blob))
        cdn='https://release-assets.githubusercontent.com/abc?sig=1'
        redirect=urllib.error.HTTPError(rel['url'],302,'Found',{'Location':cdn},None)
        self.assertEqual(ss.download(rel,Opener({rel['url']:redirect,cdn:blob})),blob)
        evil=urllib.error.HTTPError(rel['url'],302,'Found',{'Location':'https://evil.example/a.zip'},None)
        with self.assertRaises(ValueError):ss.download(rel,Opener({rel['url']:evil}))
        with self.assertRaises(ValueError):ss.download({**rel,'sha256':'0'*64},Opener({rel['url']:blob}))
        with self.assertRaises(ValueError):ss.download({**rel,'size':rel['size']+1},Opener({rel['url']:blob}))

    def test_default_opener_has_no_proxy_and_no_redirects(self):
        import urllib.request
        from sc_copilot.core import NoRedirect
        handlers=ss.opener().handlers
        self.assertTrue(any(isinstance(h,NoRedirect) for h in handlers))
        self.assertFalse(any(isinstance(h,urllib.request.ProxyHandler) and h.proxies for h in handlers))

    def test_build_note(self):
        self.assertEqual(ss.build_note('sc-alpha-5.0.0_13468618','sc-alpha-5.0.0_live_13468618'),'')
        self.assertIn('differs',ss.build_note('sc-alpha-5.0.1_13500000','sc-alpha-5.0.0_live_13468618'))
        self.assertEqual(ss.build_note('','sc-alpha-5.0.0_live_13468618'),'')


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.data=self.root/'nexus'

    def tearDown(self):self.tmp.cleanup()

    def test_folder_detection_and_override(self):
        live=live_dir(self.root)
        self.assertEqual(ss.normalise_game_dir(live.parent),live)
        with self.assertRaises(ValueError):ss.normalise_game_dir(self.root)
        self.assertEqual(ss.detect([str(self.root)]),live)   # <drive>\StarCitizen\LIVE is a known layout
        self.assertEqual(ss.resolve_game_dir({},[str(self.root)]),(live,'detected'))
        self.assertEqual(ss.resolve_game_dir({},[str(self.root/'nothing')]),(None,'none'))
        ss.set_option(self.data,'game_dir',str(live.parent))
        self.assertEqual(ss.resolve_game_dir(ss.load_state(self.data)),(live,'chosen'))
        with self.assertRaises(ValueError):ss.set_option(self.data,'game_dir',str(self.root))

    def test_full_install_backup_update_and_restore(self):
        old_cfg=b'r_DisplayInfo = 1\r\n';live=live_dir(self.root,old_cfg)
        old_ini=live/'data'/'Localization'/'english'/'global.ini';old_ini.parent.mkdir(parents=True);old_ini.write_bytes(b'old=1\n')
        ss.set_option(self.data,'game_dir',str(live))
        blob=make_zip();op=Opener(routes(blob))
        report=ss.install_latest(self.data,op)
        self.assertIn('StarStrings installed',report);self.assertIn('sc-alpha-5.0.0_live_13468618',report);self.assertIn('Added g_language',report)
        self.assertEqual(old_ini.read_bytes(),INI)
        self.assertEqual((live/'user.cfg').read_bytes(),b'r_DisplayInfo = 1\r\ng_language = english\r\n')
        backups=list((self.data/ss.BACKUP_DIR).iterdir());self.assertEqual(len(backups),1)
        self.assertEqual((backups[0]/'global.ini').read_bytes(),b'old=1\n');self.assertEqual((backups[0]/'user.cfg').read_bytes(),old_cfg)
        self.assertFalse(list(live.rglob('*.nexus-tmp')))
        state=ss.load_state(self.data)['installed'];self.assertEqual(state['sha256'],hashlib.sha256(INI).hexdigest())
        # Same release again: nothing changes and no download.
        op2=Opener(routes(blob));self.assertIn('already up to date',ss.install_latest(self.data,op2))
        self.assertEqual(op2.urls,[ss.RELEASE_API])
        text,_,_=ss.check(self.data,Opener(routes(blob)));self.assertIn('up to date',text)
        # A newer release is reported.
        newer=make_zip(ini=INI+b'new_key=1\n');text,_,update=ss.check(self.data,Opener(routes(newer,release_json(newer,name='SC LIVE Build (new)'))))
        self.assertTrue(update);self.assertIn('New StarStrings release available: SC LIVE Build (new)',text)
        # Restore puts the original files back.
        self.assertIn('Restored',ss.restore_latest(self.data))
        self.assertEqual(old_ini.read_bytes(),b'old=1\n');self.assertEqual((live/'user.cfg').read_bytes(),old_cfg)
        self.assertNotIn('installed',ss.load_state(self.data))
        with self.assertRaises(ValueError):ss.restore_latest(self.data)

    def test_restore_removes_files_that_did_not_exist(self):
        live=live_dir(self.root);ss.set_option(self.data,'game_dir',str(live))
        self.assertIn('installed',ss.install_latest(self.data,Opener(routes(make_zip()))))
        self.assertTrue((live/'user.cfg').exists())
        ss.restore_latest(self.data)
        self.assertFalse((live/'user.cfg').exists());self.assertFalse(ss.target_ini(live).exists())

    def test_existing_upper_case_user_cfg_is_reused(self):
        live=live_dir(self.root);(live/'USER.cfg').write_bytes(b'sys_spec = 2\n');ss.set_option(self.data,'game_dir',str(live))
        ss.install_latest(self.data,Opener(routes(make_zip())))
        self.assertEqual([p.name for p in live.iterdir() if p.name.casefold()=='user.cfg'],['USER.cfg'])
        self.assertEqual((live/'USER.cfg').read_bytes(),b'sys_spec = 2\ng_language = english\n')

    def test_failures_leave_game_folder_untouched(self):
        live=live_dir(self.root,b'a=1\n');ss.set_option(self.data,'game_dir',str(live))
        blob=make_zip();bad=release_json(blob);bad['assets'][1]['digest']='sha256:'+'0'*64
        report=ss.install_latest(self.data,Opener(routes(blob,bad)))
        self.assertIn('SHA-256',report);self.assertEqual((live/'user.cfg').read_bytes(),b'a=1\n');self.assertFalse(ss.target_ini(live).exists())
        offline=Opener({ss.RELEASE_API:urllib.error.URLError('down')})
        self.assertIn('Nothing in the game folder changed',ss.install_latest(self.data,offline))
        self.assertIn('unavailable',ss.check(self.data,offline)[0])
        self.assertIn('HTTP 404',ss.install_latest(self.data,Opener({ss.RELEASE_API:urllib.error.HTTPError(ss.RELEASE_API,404,'nf',{},None)})))

    def test_settings_in_use_stop_an_install_and_restore_before_the_game_folder_changes(self):
        live=live_dir(self.root,b'a=1\n');ss.set_option(self.data,'game_dir',str(live));busy=PermissionError(13,'in use')
        with patch.object(ss,'read_state',side_effect=busy):
            with self.assertRaisesRegex(ValueError,'in use'):ss.install(live,INI,{'name':'r1'},self.data)
            self.assertFalse(ss.target_ini(live).exists());self.assertFalse((self.data/ss.BACKUP_DIR).exists())
        ss.install(live,INI,{'name':'r1'},self.data)
        with patch.object(ss,'read_state',side_effect=busy),self.assertRaises(PermissionError):ss.restore_latest(self.data)
        self.assertEqual(ss.target_ini(live).read_bytes(),INI)
        with patch.object(ss,'read_state',side_effect=busy):self.assertIn('Latest StarStrings release',ss.check(self.data,Opener(routes(make_zip())),drives=[str(self.root)])[0])
        self.assertEqual(ss.load_state(self.data)['installed']['name'],'r1')

    def test_a_failed_game_file_write_leaves_the_old_file_and_no_temporary_one(self):
        live=live_dir(self.root,b'a=1\n')
        with patch.object(ss.os,'replace',side_effect=PermissionError(13,'in use')),self.assertRaises(PermissionError):ss._atomic_write(live/'user.cfg',b'x')
        self.assertEqual((live/'user.cfg').read_bytes(),b'a=1\n');self.assertFalse(list(live.rglob('*.nexus-tmp')))

    def test_missing_folder_reports_without_network(self):
        op=Opener({})
        self.assertIn('not found',ss.install_latest(self.data,op,drives=[]));self.assertEqual(op.urls,[])

    def test_backups_are_pruned(self):
        live=live_dir(self.root);ss.set_option(self.data,'game_dir',str(live))
        for i in range(ss.KEEP_BACKUPS+2):
            ss.install(live,INI,{'name':f'r{i}'},self.data,now=1_700_000_000+i)
        kept=sorted((self.data/ss.BACKUP_DIR).iterdir())
        self.assertEqual(len(kept),ss.KEEP_BACKUPS+1)      # the newest ones, and always the first
        self.assertFalse(json.loads((kept[0]/'manifest.json').read_text())['ini_existed'])

    def test_local_status_detects_replaced_file_and_build_drift(self):
        live=live_dir(self.root);ss.set_option(self.data,'game_dir',str(live))
        ss.install(live,INI,{'name':'r1'},self.data,build='sc-alpha-5.0.0_live_13468618')
        (live/'build_manifest.id').write_text(json.dumps({'Data':{'Branch':'sc-alpha-5.0.1','RequestedP4ChangeNum':'13600000'}}))
        text,_,_=ss.local_status(self.data);self.assertIn('installed: r1',text);self.assertIn('differs',text)
        ss.target_ini(live).write_bytes(b'patched=1\n')
        self.assertIn('changed since Nexus installed',ss.local_status(self.data)[0])
        ss.target_ini(live).unlink();self.assertIn('missing',ss.local_status(self.data)[0])

    def test_state_file_is_bounded_and_filtered(self):
        self.data.mkdir();(self.data/ss.STATE_NAME).write_text('[1,2]');self.assertEqual(ss.load_state(self.data),{})
        ss.save_state(self.data,{'check_on_launch':True,'secret':'x'});self.assertEqual(ss.load_state(self.data),{'check_on_launch':True})
        with self.assertRaises(ValueError):ss.set_option(self.data,'secret',1)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class ControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def make(self,state=None):
        from PySide6.QtWidgets import QPlainTextEdit,QPushButton,QVBoxLayout,QWidget
        from sc_copilot import starstrings_qt
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.data=Path(tmp.name)
        if state:ss.save_state(self.data,state)
        p=patch.object(starstrings_qt,'DATA',self.data);p.start();self.addCleanup(p.stop)
        class W:
            closing=False;worker=None;kb=None
            def __init__(s):s.diagnostics=QPlainTextEdit();s.output=QPlainTextEdit();s.jobs=[]
            def run_job(s,op,cb):s.jobs.append(op);cb(op());return True
        self.w=W();page=QWidget();self.addCleanup(page.deleteLater);layout=QVBoxLayout(page);names=[]
        def button(parent,name,fn,busy=True):
            b=QPushButton(name);b.clicked.connect(fn);parent.addWidget(b);names.append(name);return b
        with patch.object(starstrings_qt.QTimer,'singleShot') as timer:
            c=starstrings_qt.Controls(self.w,layout,button)
        return c,names,timer

    def test_controls_and_options(self):
        c,names,timer=self.make()
        self.assertIn('Install / update StarStrings (internet, backs up first)',names)
        self.assertFalse(c.launch.isChecked());self.assertFalse(c.auto.isEnabled());timer.assert_not_called()
        c.launch.setChecked(True);self.assertTrue(ss.load_state(self.data)['check_on_launch']);self.assertTrue(c.auto.isEnabled())
        c.auto.setChecked(True);self.assertTrue(ss.load_state(self.data)['auto_install'])
        c.launch.setChecked(False);self.assertFalse(ss.load_state(self.data)['auto_install'])

    def test_launch_check_schedules_and_reports(self):
        from sc_copilot import starstrings_qt
        c,_,timer=self.make({'check_on_launch':True})
        timer.assert_called_once()
        with patch.object(starstrings_qt.starstrings,'check',return_value=('Folder.\nNew StarStrings release available: X.',{'name':'X'},True)):
            c.launch_check()
        self.assertIn('New StarStrings release available: X.',self.w.output.toPlainText());self.assertIn('Install / update',self.w.output.toPlainText())
        with patch.object(starstrings_qt.starstrings,'check',return_value=('ok',{'name':'X'},False)):c.launch_check()
        self.assertIn('up to date',c.notice.text())

    def test_launch_auto_install_only_after_first_manual_install(self):
        from sc_copilot import starstrings_qt
        c,_,_=self.make({'check_on_launch':True,'auto_install':True})
        with patch.object(starstrings_qt.starstrings,'check',return_value=('r',{'name':'X'},True)),\
             patch.object(starstrings_qt.starstrings,'install_latest',return_value='StarStrings installed: X.') as inst:
            c.launch_check();inst.assert_not_called()
            ss.save_state(self.data,{**ss.load_state(self.data),'installed':{'name':'old'}})
            c.launch_check();inst.assert_called_once()
        self.assertIn('StarStrings installed: X.',self.w.output.toPlainText())

    def test_install_asks_first(self):
        from sc_copilot import starstrings_qt
        c,_,_=self.make()
        with patch.object(starstrings_qt.starstrings,'local_status',return_value=('f',{},Path('x'))),\
             patch.object(starstrings_qt.QMessageBox,'question',return_value=starstrings_qt.QMessageBox.StandardButton.No):
            c.install()
        self.assertEqual(self.w.jobs,[])


if __name__=='__main__':unittest.main()
