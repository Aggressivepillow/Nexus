import importlib.util
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import buttons as b

RIGHT=b.Device('231D','0200','aaaaaaaa','VKBsim Gladiator EVO R')
LEFT=b.Device('231D','0201','bbbbbbbb','VKBsim Gladiator EVO L')
def stick(number,device=RIGHT):return b.Button('stick',number,device)


class Saved(unittest.TestCase):
    def test_round_trip(self):
        for button in (stick(12),stick(1,b.Device('044F','0402','0123abcd','Odd: name, 2')),b.Button('mouse',4)):
            self.assertEqual(b.parse(button.save()),button)
    def test_rejects_what_nexus_did_not_write(self):
        for text in ('',None,7,'mouse:1','mouse:2','mouse:9','stick:231D:0200:aaaaaaaa:0:x','stick:231D:0200:aaaaaaaa:300:x','stick:231d:0200:aaaaaaaa:1:x','stick:231D:0200:aaaaaaaa:1:a\nb','key:A'):
            self.assertIsNone(b.parse(text),text)
    def test_labels(self):
        self.assertEqual(stick(12).label(),'VKBsim Gladiator EVO R, button 12')
        self.assertIn('VKB',stick(3,b.Device('231D','0200','aaaaaaaa')).label())
        self.assertEqual(b.Button('mouse',4).label(),'Mouse side button 1 (back)')
    def test_split_reports(self):
        body=(3).to_bytes(4,'little')+(2).to_bytes(4,'little')+b'abcdef'
        self.assertEqual(b.split_reports(body),[b'abc',b'def'])
        self.assertEqual(b.split_reports(body[:-1]),[]);self.assertEqual(b.split_reports(bytes(8)),[])


class Rules(unittest.TestCase):
    def setUp(self):
        self.now=0.0;self.events=[];self.found=[]
        self.t=b.Tracker(lambda n,d:self.events.append((n,d)),self.found.append,clock=lambda:self.now)
        self.t.attach(1,RIGHT);self.t.attach(2,LEFT);self.now=1.0
    def take(self):out=self.events[:];self.events.clear();return out
    def test_press_hold_release(self):
        self.t.choose({'talk':stick(5),'silence':stick(5,LEFT)})
        self.t.report(1,0,[5]);self.t.report(1,0,[5,6]);self.assertEqual(self.take(),[('talk',True)])
        self.t.report(1,0,[6]);self.assertEqual(self.take(),[('talk',False)])
        self.t.report(2,0,[5]);self.assertEqual(self.take(),[('silence',True)])
    def test_other_buttons_and_sticks_are_ignored(self):
        self.t.choose({'talk':stick(5)});self.t.report(1,0,[4]);self.t.report(2,0,[5]);self.t.report(9,0,[5]);self.assertEqual(self.take(),[])
        self.assertTrue(self.t.wants(1));self.assertFalse(self.t.wants(2));self.assertFalse(self.t.wants_mouse())
    def test_split_report_ids_do_not_release_each_other(self):
        self.t.choose({'talk':stick(5)});self.t.report(1,1,[5]);self.t.report(1,2,[]);self.assertEqual(self.take(),[('talk',True)])
        self.t.report(1,1,[]);self.assertEqual(self.take(),[('talk',False)])
    def test_unplugging_releases(self):
        self.t.choose({'talk':stick(5)});self.t.report(1,0,[5]);self.t.detach(1);self.assertEqual(self.take(),[('talk',True),('talk',False)])
        self.assertFalse(self.t.connected(stick(5)))
    def test_switch_left_on_does_not_talk_at_start(self):
        self.t.choose({'talk':stick(5)});self.t.detach(1);self.t.attach(1,RIGHT)
        self.t.report(1,0,[5]);self.now+=1;self.t.report(1,0,[5]);self.assertEqual(self.take(),[])
        self.t.report(1,0,[]);self.t.report(1,0,[5]);self.assertEqual(self.take(),[('talk',True)])
    def test_other_usb_port_same_model(self):
        moved=b.Device(RIGHT.vid,RIGHT.pid,'cccccccc',RIGHT.name);self.t.detach(1);self.t.attach(3,moved);self.now+=1
        self.assertTrue(self.t.connected(stick(5)));self.t.attach(4,b.Device(RIGHT.vid,RIGHT.pid,'dddddddd',RIGHT.name))
        self.assertFalse(self.t.connected(stick(5)))   # two alike: never guess
    def test_capture_skips_switches_and_does_not_fire(self):
        self.t.choose({'talk':stick(7)});self.t.capture()
        self.t.report(1,0,[20,21]);self.assertEqual(self.found,[])
        self.t.report(1,0,[7,20,21]);self.assertEqual(self.found,[stick(7)]);self.assertEqual(self.take(),[])
        self.t.choose({'talk':self.found[0]});self.t.report(1,0,[7,20,21]);self.assertEqual(self.take(),[])
        self.t.report(1,0,[20]);self.t.report(1,0,[7,20]);self.assertEqual(self.take(),[('talk',True)])
    def test_capture_when_first_report_is_the_press(self):
        self.t.capture();self.t.report(2,0,[3]);self.t.report(2,0,[]);self.assertEqual(self.found,[stick(3,LEFT)])
    def test_capture_mouse_and_cancel(self):
        self.t.mouse([]);self.t.capture();self.t.mouse([1,2]);self.assertEqual(self.found,[]);self.t.mouse([4]);self.assertEqual(self.found,[b.Button('mouse',4)])
        self.t.mouse([]);self.t.capture();self.t.capture(False);self.t.mouse([5]);self.assertEqual(len(self.found),1);self.assertTrue(self.t.idle())
    def test_changing_the_choice_while_held_releases(self):
        self.t.choose({'talk':b.Button('mouse',4)});self.t.mouse([4]);self.t.choose({});self.assertEqual(self.take(),[('talk',True),('talk',False)])
    def test_choosing_again_keeps_the_hold(self):
        self.t.choose({'talk':stick(5)});self.t.report(1,0,[5]);self.t.choose({'talk':stick(5),'silence':stick(6)});self.assertEqual(self.take(),[('talk',True)])


class UnannouncedStick(unittest.TestCase):
    """Reports from a stick Windows did not announce: the reader looks it up itself, once."""
    def reader(self,known):
        self.tried=[];self.events=[];t=b.Tracker(lambda n,d:self.events.append((n,d)));t.choose({'talk':stick(3)});r=b.Reader(t);r.preparsed={};r.refused=set()
        head=b.ctypes.sizeof(b.Header);body=(9).to_bytes(4,'little')+(1).to_bytes(4,'little')+bytes(9);self.raw=bytes(b.Header(2,head+len(body),77,None))+body
        class User:
            @staticmethod
            def GetRawInputData(raw,what,data,size,head):
                if data is None:size._obj.value=len(self.raw)
                else:b.ctypes.memmove(data,self.raw,len(self.raw))
                return len(self.raw)
        def attach(handle):
            self.tried.append(handle)
            if known:r.preparsed[handle]=object();t.attach(handle,RIGHT);t.seen[handle]-=1
        r.user=User();r._attach=attach;r._pressed=lambda parsed,report:[3];return r
    def test_it_is_attached_and_its_press_counts(self):
        r=self.reader(True);r._input(1);r._input(1);self.assertEqual(self.tried,[77]);self.assertEqual(self.events,[('talk',True)])
    def test_a_device_that_is_not_a_stick_is_tried_once(self):
        r=self.reader(False);r._input(1);r._input(1);self.assertEqual(self.tried,[77]);self.assertEqual(self.events,[])


@unittest.skipUnless(sys.platform=='win32','n/a on this platform: Windows Raw Input')
class Windows(unittest.TestCase):
    def test_reader_starts_lists_and_stops(self):
        problems=[];t=b.Tracker(lambda n,d:None);t.choose({'talk':b.Button('mouse',4)});r=b.Reader(t,problems.append)
        for _ in range(2):   # the registration must be undone, or the second start would fail
            self.assertTrue(r.start());self.assertTrue(r.ready.wait(5));time.sleep(0.1);self.assertEqual(problems,[]);self.assertTrue(r.running())
            thread=r.thread;r.stop();self.assertFalse(thread.is_alive())
        self.assertEqual(problems,[])
    def test_report_reader_accepts_every_listed_device(self):
        t=b.Tracker(lambda n,d:None);r=b.Reader(t);r.user,r.kernel,r.hid=b._windows();r.preparsed={}
        for handle in r._list():r._attach(handle)
        for device in t.devices.values():self.assertEqual(len(device.unit),8)
        self.assertIsNone(r._pressed(b.ctypes.create_string_buffer(64),b'\0'*8))   # not a real device description


class OffWindows(unittest.TestCase):
    @unittest.skipIf(sys.platform=='win32','n/a on this platform: covers other systems')
    def test_says_so(self):
        problems=[];self.assertFalse(b.Reader(b.Tracker(lambda n,d:None),problems.append).start());self.assertIn('Windows',problems[0])


class FakeReader:
    def __init__(self,tracker,failed):self.tracker=tracker;self.failed=failed;self.on=False
    def start(self):self.on=True
    def stop(self):self.on=False


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'PySide6 missing')
class Rows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        from sc_copilot.buttons_qt import ButtonInput,ButtonRow
        self.source=ButtonInput(reader=FakeReader);self.source.start();self.talk=ButtonRow(self.source,'talk');self.silence=ButtonRow(self.source,'silence')
        self.saved=[];self.talk.saved.connect(self.saved.append);self.t=self.source.tracker
    def test_choose_clear_and_reader_only_when_needed(self):
        self.assertFalse(self.source.reader.on);self.talk.pick.click();self.assertTrue(self.source.reader.on)
        self.t.mouse([4]);self.t.mouse([]);self.app.processEvents()
        self.assertEqual(self.saved,['mouse:4']);self.assertIn('side button 1',self.talk.shown.text());self.assertTrue(self.source.reader.on)
        self.talk.clear.click();self.assertEqual(self.saved,['mouse:4','']);self.assertFalse(self.source.reader.on);self.assertEqual(self.talk.shown.text(),'None')
    def test_one_button_cannot_have_both_jobs(self):
        self.source.choose('silence','mouse:4');self.talk.pick.click();self.t.mouse([4]);self.app.processEvents()
        self.assertEqual(self.saved,[]);self.assertIn('other job',self.talk.shown.text())
    def test_second_pick_cancels_the_first(self):
        self.talk.pick.click();self.silence.pick.click();self.assertFalse(self.talk.waiting());self.assertTrue(self.t.capturing)
        self.t.mouse([5]);self.app.processEvents();self.assertEqual(self.saved,[]);self.assertEqual(self.source.chosen['silence'].number,5)
    def test_presses_arrive_on_the_qt_thread(self):
        from PySide6.QtCore import QObject,Slot
        seen=[]
        class Host(QObject):
            @Slot(str,bool)
            def moved(self,name,down):seen.append((name,down,threading.current_thread() is threading.main_thread()))
        host=Host();self.source.moved.connect(host.moved);self.source.choose('talk','mouse:4')
        worker=threading.Thread(target=self.t.mouse,args=([4],));worker.start();worker.join();self.assertEqual(seen,[])
        self.app.processEvents();self.assertEqual(seen,[('talk',True,True)])
    def test_unplugged_stick_and_trouble_are_shown(self):
        self.source.choose('talk',stick(5).save());self.talk.refresh();self.assertIn('not connected',self.talk.shown.text())
        self.t.attach(1,RIGHT);self.app.processEvents();self.assertNotIn('not connected',self.talk.shown.text())
        self.talk.pick.click();self.source.trouble.emit('No luck.');self.app.processEvents();self.assertEqual(self.talk.shown.text(),'No luck.');self.assertFalse(self.talk.waiting())


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'PySide6 missing')
class InWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):Rows.setUpClass();cls.app=Rows.app
    def window(self,**saved):
        from sc_copilot import buttons_qt,desktop,settings
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        for patcher in (patch.object(desktop,'DATA',Path(folder.name)),patch.object(buttons_qt.ButtonInput.__init__,'__defaults__',(None,FakeReader))):patcher.start();self.addCleanup(patcher.stop)
        if saved:settings.save(Path(folder.name)/'desktop-settings.json',saved)
        w=desktop.Window();self.addCleanup(w.close);return w
    def test_saved_buttons_reach_talk_and_silence(self):
        w=self.window(talk_button=stick(5).save(),silence_button='mouse:4');calls=[]
        w.talk_pressed=lambda s:calls.append(('down',s));w.talk_released=lambda s:calls.append(('up',s));w.silence_pressed=lambda:calls.append('quiet')
        self.assertFalse(w.stick_buttons.reader.on);w.start_keys();self.assertTrue(w.stick_buttons.reader.on)
        t=w.stick_buttons.tracker;t.attach(1,RIGHT);t.seen[1]-=1;t.report(1,0,[5]);t.report(1,0,[]);t.mouse([4]);t.mouse([]);self.app.processEvents()
        self.assertEqual(calls,[('down','button'),('up','button'),'quiet'])
        w.close();self.assertFalse(w.stick_buttons.reader.on)
    def test_choice_is_saved_and_survives_save_settings(self):
        from sc_copilot import settings
        w=self.window();w.talk_button.pick.click();w.stick_buttons.tracker.mouse([5]);self.app.processEvents()
        self.assertEqual(settings.load(w.settings_path)['talk_button'],'mouse:5');w.save_settings()
        saved=settings.load(w.settings_path);self.assertEqual((saved['talk_button'],saved['silence_button']),('mouse:5',''))
        self.assertEqual(settings.validate({'talk_button':'mouse:1','silence_button':'junk'})['talk_button'],'')
        self.assertEqual(settings.validate({'talk_button':'mouse:4','silence_button':'mouse:4'})['silence_button'],'')
    def test_copilot_mode_answers_a_press_in_flight_without_another_switch(self):
        w=self.window();w.capturing=lambda:False;began=[]
        def begin():began.append(1);w.capturing=lambda:True
        w.begin_recording=begin;w.talk_pressed('button');self.assertEqual(began,[])      # hidden, nothing allowed yet
        w.copilot_saved=[False]*4;w.background_wake_active=lambda:True;w.talk_pressed('button')
        self.assertEqual((began,w.background_capture,w.background_origin),([1],True,'wake'));w.copilot_saved=None
    def test_press_takes_over_from_always_listening(self):
        w=self.window();w.show();order=[];w.open_capture=True
        w.cancel_open_listen=lambda:(order.append('cancel'),setattr(w,'open_capture',False));w.begin_recording=lambda:order.append('begin')
        w.talk_pressed('button');self.assertEqual(order,['cancel','begin'])


if __name__=='__main__':unittest.main()
