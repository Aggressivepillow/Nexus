import hashlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from sc_copilot import self_update as su
from sc_copilot.release import VERSION

BODY=b'installer '*200000
SHA=hashlib.sha256(BODY).hexdigest()
OFFER=su.Offer('99.1.0',len(BODY),SHA)


def release(version='99.1.0',**changes):
    asset=dict(name=f'Nexus-Setup-{version}.exe',size=len(BODY),digest='sha256:'+SHA,state='uploaded',uploader={'login':'github-actions[bot]'},browser_download_url='https://evil.invalid/x.exe')
    asset.update(changes);return dict(tag_name='v'+version,draft=False,prerelease=False,assets=[dict(name='SHA256SUMS.txt'),asset])


class Web:
    """Answers each request with the next item: bytes, or (code, headers) for an HTTP error."""
    def __init__(self,*answers):self.answers=list(answers);self.asked=[]
    def open(self,request,timeout=None):
        self.asked.append(request);answer=self.answers.pop(0)
        if isinstance(answer,bytes):return io.BytesIO(answer)
        if isinstance(answer,Exception):raise answer
        raise urllib.error.HTTPError(request.full_url,answer[0],'x',answer[1],None)


ASSETS=(302,{'Location':'https://release-assets.githubusercontent.com/x?sig=1'})


class OfferTests(unittest.TestCase):
    def test_a_newer_release_is_offered_from_our_own_address(self):
        found=su.offer(release());self.assertEqual(found,OFFER)
        self.assertEqual(found.url,'https://github.com/Aggressivepillow/Nexus/releases/download/v99.1.0/Nexus-Setup-99.1.0.exe')

    def test_same_or_older_is_no_update(self):
        self.assertIsNone(su.offer(release(VERSION)));self.assertIsNone(su.offer(release('0.1.0')));self.assertIsNone(su.offer({'tag_name':'v0.8.0'}))

    def test_what_cannot_be_trusted_is_refused(self):
        for changes in (dict(digest=None),dict(digest='sha256:short'),dict(digest='md5:'+SHA),dict(uploader={'login':'Aggressivepillow'}),dict(uploader=None),dict(state='starter'),
                        dict(size=5),dict(size=True),dict(size=su.MAX_SIZE+1),dict(size='9'),dict(name='Other.exe')):
            with self.subTest(changes),self.assertRaises(ValueError):su.offer(release(**changes))
        for extra in (dict(draft=True),dict(prerelease=True),dict(tag_name='v99.1.0-beta'),dict(tag_name='v99.1.0/../../x'),dict(tag_name=None),dict(assets=None)):
            with self.subTest(extra),self.assertRaises(ValueError):su.offer({**release(),**extra})
        twice=release();twice['assets']*=2;self.assertRaises(ValueError,su.offer,twice);self.assertRaises(ValueError,su.offer,[])

    def test_check_says_what_happened_and_sends_nothing_personal(self):
        web=Web(json.dumps(release()).encode());found,text=su.check(web);self.assertEqual(found,OFFER);self.assertIn('99.1.0',text)
        self.assertEqual({k.lower() for k in web.asked[0].headers},{'accept','user-agent'});self.assertIsNone(web.asked[0].data)
        for answer,words in ((json.dumps(release(VERSION)).encode(),'newest'),((404,{}),'published'),((403,{}),'403'),((302,{'Location':'https://evil.invalid'}),'302'),(OSError(),'OSError'),
                             (b'{"tag_name":"v1.0.0","tag_name":"v2.0.0"}','Could not'),(b'\xff','not readable'),(b' '*(su.CHUNK+2),'too long')):
            with self.subTest(words):found,text=su.check(Web(answer));self.assertIsNone(found);self.assertIn(words,text)


class FileTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.data=Path(temp.name);(self.data/'desktop-settings.json').write_text('{}');self.file=su.folder(self.data)/OFFER.name

    def test_download_is_checked_and_used_again(self):
        seen=[];web=Web(ASSETS,BODY);self.assertEqual(su.run(self.data,OFFER,web,seen.append),'');self.assertEqual(self.file.read_bytes(),BODY);self.assertEqual(seen[-1],'100')
        self.assertEqual(su.run(self.data,OFFER,Web()),'')      # no second download
        self.file.write_bytes(BODY[:-1]+b'!');self.assertEqual(su.run(self.data,OFFER,Web(BODY)),'');self.assertEqual(self.file.read_bytes(),BODY)

    def test_bad_downloads_leave_nothing(self):
        for answers,words in (((BODY[:-1]+b'!',),'checksum'),((BODY[:-9],),'checksum'),((BODY+b'x',),'larger'),(((302,{'Location':'https://evil.invalid/x'}),),'unexpected address'),
                              (((302,{'Location':'http://github.com/x'}),),'unexpected address'),((ASSETS,)*4,'too many'),(((404,{}),),'404'),((OSError(),),'OSError')):
            with self.subTest(words):
                text=su.run(self.data,OFFER,Web(*answers));self.assertIn(words,text);self.assertIn('Nothing was changed',text);self.assertEqual(list(su.folder(self.data).iterdir()),[])
        self.assertEqual((self.data/'desktop-settings.json').read_text(),'{}')

    def test_stop_and_full_disk(self):
        import threading
        stop=threading.Event();stop.set();self.assertIn('stopped',su.run(self.data,OFFER,Web(BODY),cancel=stop));self.assertFalse(self.file.exists())
        with patch('sc_copilot.self_update.shutil.disk_usage') as disk:disk.return_value.free=10;self.assertIn('disk space',su.run(self.data,OFFER,Web(BODY)))

    def test_stop_counts_while_the_finished_file_is_checked(self):
        import threading
        stop=threading.Event();self.assertEqual(su.run(self.data,OFFER,Web(BODY),lambda p:stop.set() if p=='100' else None,stop),su.STOPPED)
        self.assertEqual(su.run(self.data,OFFER,Web()),'')      # the checked file is kept for the next try

    def begin(self,offer=OFFER,**options):
        calls=[];problem=su.start(self.data,offer,Path('C:/Users/A B/SC-CoPilot'),popen=options.get('popen',lambda *a,**k:calls.append((a,k))));return problem,calls

    def ready(self):self.file.parent.mkdir(exist_ok=True);self.file.write_bytes(BODY)

    @unittest.skipIf(os.name=='nt','n/a on this platform: changes the library folder of the test process')
    def test_start_runs_only_the_checked_file_and_remembers_it(self):
        self.ready()
        with patch.dict(os.environ,{'_PYI_ARCHIVE_FILE':'x','_MEIPASS2':'x','KEEP':'1'}):problem,calls=self.begin()
        self.assertEqual(problem,'');(args,),options=calls[0];self.assertEqual(args[0],str(self.file));self.assertIn('/NEXUSUPDATE=1',args);self.assertIn('/SILENT',args)
        self.assertEqual(args[-1],'/DIR='+str(Path('C:/Users/A B/SC-CoPilot')));self.assertNotIn('shell',options);self.assertEqual(options['env']['KEEP'],'1');self.assertFalse([k for k in options['env'] if k.startswith(('_PYI','_MEI'))])
        self.assertEqual(su.outcome(self.data,'99.1.0'),(True,'99.1.0'));self.assertIsNone(su.outcome(self.data))      # told once

    def test_a_file_changed_after_the_download_never_runs(self):
        self.ready();self.file.write_bytes(BODY[:-1]+b'!');problem,calls=self.begin();self.assertIn('changed',problem);self.assertEqual(calls,[]);self.assertFalse(self.file.exists());self.assertIsNone(su.outcome(self.data))

    def test_never_an_older_version(self):
        problem,calls=self.begin(su.Offer(VERSION,len(BODY),SHA));self.assertTrue(problem);self.assertEqual(calls,[])

    @unittest.skipIf(os.name=='nt','n/a on this platform: changes the library folder of the test process')
    def test_windows_refusing_to_start_it(self):
        def refuse(*a,**k):raise PermissionError()
        self.ready();problem,_=self.begin(popen=refuse);self.assertIn('PermissionError',problem);self.assertIsNone(su.outcome(self.data))

    def test_outcome_of_an_unfinished_update_and_damaged_notes(self):
        home=su.folder(self.data);home.mkdir();note=home/su.PENDING
        note.write_text('{"version":"99.1.0"}');self.assertEqual(su.outcome(self.data),(False,'99.1.0'))
        for bad in ('','[]','{"version":5}','{"version":"x"}','{}'):note.write_text(bad);self.assertIsNone(su.outcome(self.data))

    def test_tidy_keeps_only_a_newer_installer(self):
        self.ready();old=self.file.with_name('Nexus-Setup-0.1.0.exe');half=self.file.with_name(OFFER.name+'.partial');old.write_bytes(b'x');half.write_bytes(b'x');su.tidy(self.data)
        self.assertEqual([p.name for p in self.file.parent.iterdir()],[OFFER.name]);su.tidy(self.data/'none')

    def test_only_an_installed_copy_updates_itself(self):self.assertIsNone(su.installed_folder())


class PublishingTests(unittest.TestCase):
    root=Path(__file__).resolve().parents[1]
    def test_only_the_last_job_may_write_and_only_for_main(self):
        text=(self.root/'.github/workflows/windows.yml').read_text(encoding='utf-8');before,after=text.split('\n  publish:\n')
        self.assertNotIn('write',before.replace('Write-Host','').replace('may write',''));self.assertEqual(text.count('contents: write'),1)
        self.assertIn("if: github.event_name == 'push' && github.ref == 'refs/heads/main'",after);self.assertIn('needs: build',after)

    def test_user_data_and_secrets_stop_a_release(self):
        sys.path.insert(0,str(self.root))
        from scripts.release_contents import review
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'lib'/'sounds').mkdir(parents=True);(root/'Nexus.exe').write_bytes(b'C:\\Users\\builder\\x');(root/'lib'/'sounds'/'a.wav').write_bytes(b'x')
            self.assertEqual(review(root),([],{'builder':'Nexus.exe'}))
            for name,body in (('memory.json',b'{}'),('a/knowledge.sqlite-wal',b''),('.env',b''),('portraits/me.png',b''),('notes.txt',b'x'*(8*1024*1024-10)+b'ghp_'+b'a'*36)):
                with self.subTest(name):path=root/name;path.parent.mkdir(exist_ok=True);path.write_bytes(body);self.assertEqual(len(review(root)[0]),1);path.unlink()

    def test_release_notes_name_the_version_and_the_limits(self):
        sys.path.insert(0,str(self.root))
        from scripts.release_notes import notes
        text=notes();self.assertIn(VERSION,text);self.assertIn('unofficial',text);self.assertIn('not signed',text)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'PySide6 is not installed')
class WindowTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([]);temp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(temp.cleanup);self.data=Path(temp.name)
        for change in (patch.object(desktop,'DATA',self.data),patch.object(su,'installed_folder',lambda:Path('C:/Nexus'))):change.start();self.addCleanup(change.stop)
        self.w=desktop.Window();self.addCleanup(self.w.close);self.u=self.w.updater

    def finish(self):
        worker=self.u.worker
        if worker is not None:worker.wait(5000)
        for _ in range(20):self.app.processEvents()

    def find(self,offer=OFFER,asked=False):
        with patch.object(su,'check',lambda:(offer,'result')):self.assertTrue(self.u.check(asked));self.finish()

    def test_the_controls_have_their_own_settings_page(self):
        pages=self.w.settings_sections;page=pages.widget(pages.titles.index('Updates'))
        for control in (self.u.auto,self.u.look,self.w.everyday.news):self.assertTrue(page.isAncestorOf(control))

    def test_it_is_on_and_can_be_turned_off(self):
        self.assertTrue(self.u.auto.isChecked());self.u.auto.setChecked(False);self.assertEqual(self.w.release_settings.value('enabled'),'no')
        with patch.object(self.u,'check',side_effect=AssertionError('no check')):self.u.tick()

    def test_a_new_version_is_told_once_and_shown(self):
        self.assertTrue(self.u.banner.isHidden());self.find();self.assertFalse(self.u.banner.isHidden());self.assertIn('99.1.0',self.u.note.text());self.u.put_off();self.assertTrue(self.u.banner.isHidden())
        self.find();self.assertEqual(self.w.output.toPlainText().count('Nexus 99.1.0 is out'),1);self.assertIsNone(self.u.chosen)

    def test_skipping_hides_it_until_asked(self):
        self.find();self.u.skip_version();self.find();self.assertTrue(self.u.banner.isHidden());self.find(asked=True);self.assertFalse(self.u.banner.isHidden())

    def press(self,problem=''):
        with patch.object(su,'run',lambda *a,**k:problem):self.u.press();self.finish()

    def test_a_failed_download_can_be_tried_again(self):
        self.find();self.press('The download did not work: x.');self.assertIn('did not work',self.u.note.text());self.assertEqual(self.u.go.text(),'Try again');self.assertTrue(self.u.go.isEnabled());self.assertIsNone(self.u.chosen)

    def test_stop_at_the_last_moment_never_installs(self):
        self.find()
        with patch.object(self.w,'close') as close,patch.object(su,'run',lambda *a,**k:''):
            self.u.press();self.u.worker.wait(5000);self.u.put_off();self.finish();close.assert_not_called()      # Stop is pressed when the worker is done
        self.assertIsNone(self.u.chosen);self.assertIn('stopped',self.u.note.text());self.assertEqual(self.u.go.text(),'Try again')

    def test_update_now_during_a_check_says_so(self):
        self.find()
        with patch.object(self.u,'job',return_value=False):self.u.press()
        self.assertIn('Still looking',self.u.note.text());self.assertTrue(self.u.go.isEnabled())

    def test_while_the_game_runs_it_waits_for_a_second_click(self):
        self.find()
        with patch('sc_copilot.awareness.process_status',lambda:'StarCitizen.exe observed'),patch.object(self.w,'close') as close:
            self.press();close.assert_not_called();self.assertEqual(self.u.go.text(),'Install now');self.u.press();close.assert_called_once();self.assertEqual(self.u.chosen,OFFER)

    def test_the_installer_starts_only_after_a_click_and_after_closing(self):
        with patch('sc_copilot.awareness.process_status',return_value='not observed'),patch.object(su,'start',return_value='') as start:
            self.u.install();start.assert_not_called();self.find()
            with patch.object(self.w,'close') as close:self.press();close.assert_called_once();start.assert_not_called()
            self.u.install();start.assert_called_once_with(self.data,OFFER,Path('C:/Nexus'))

    def test_a_copy_without_installer_opens_the_page(self):
        with patch.object(su,'installed_folder',lambda:None),patch.object(self.w,'open_release_page') as page:
            self.find();self.assertEqual(self.u.go.text(),'Open release page');self.u.press();page.assert_called_once();self.assertIsNone(self.u.worker)

    def test_the_next_start_says_how_it_went(self):
        home=su.folder(self.data);home.mkdir();(home/su.PENDING).write_text('{"version":"99.1.0"}');self.u.start();self.assertIn('did not finish',self.w.output.toPlainText())
        (home/su.PENDING).write_text(json.dumps(dict(version=VERSION)));self.u.start();self.assertIn('is updated to '+VERSION,self.w.output.toPlainText())


if __name__=='__main__':unittest.main()
