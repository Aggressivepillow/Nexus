import os,sys,tempfile,unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from sc_copilot import hotkey,settings


class KeyNameTests(unittest.TestCase):
    def test_written_one_way(self):
        self.assertEqual(hotkey.clean('shift+ctrl+f9'),'Ctrl+Shift+F9');self.assertEqual(hotkey.clean('page down'),'Page Down')
        self.assertEqual(hotkey.parse('Ctrl+Alt+F9'),(3,0x78));self.assertEqual(hotkey.parse('Pause'),(0,0x13))
    def test_keys_the_game_needs_are_refused(self):
        for key in ('W','Space','1','Shift+W','Left','Alt+F4','F12','Ctrl+C','','Ctrl','Ctrl+Ctrl+F9','F9+Ctrl','F25','Ctrl+?',None,'F9'*40):
            with self.subTest(key),self.assertRaises(ValueError):hotkey.parse(key)
            self.assertEqual(hotkey.clean(key),'')
        self.assertEqual(hotkey.clean('ctrl+w'),'Ctrl+W')
    def test_settings_keep_only_usable_keys(self):
        self.assertEqual([settings.validate({'talk_key':k})['talk_key'] for k in ('alt+f8','W',5)],['Alt+F8','Ctrl+Alt+F9','Ctrl+Alt+F9'])
        self.assertEqual([settings.validate({'stop_key':k})['stop_key'] for k in ('pause','W','Ctrl+Alt+F9')],['Pause','',''])


@unittest.skipUnless(find_spec('PySide6'),'PySide6 missing')
class KeyWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        from sc_copilot import desktop
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);patcher=patch.object(desktop,'DATA',Path(folder.name));patcher.start();self.addCleanup(patcher.stop)
        self.w=w=desktop.Window();self.addCleanup(w.close);w.show();self.calls=[];w.on=False
        w.capturing=lambda:w.on
        def begin():w.on=True;self.calls.append('begin')
        def finish():w.on=False;w.talk_source=None;w.hold_timer.stop();self.calls.append('finish')
        w.begin_recording=begin;w.finish_recording=finish
    def test_toggle_and_hold(self):
        w=self.w;w.talk_pressed('button');w.talk_released('button');self.assertEqual(self.calls,['begin']);w.talk_pressed('button');self.assertEqual(self.calls,['begin','finish'])
        w.global_hold.setChecked(True);self.calls.clear();w.talk_pressed('button');self.assertFalse(w.hold_timer.isActive());w.check_global_hold();w.talk_released('key');self.assertEqual(self.calls,['begin'])
        w.talk_pressed('key');self.assertEqual(self.calls,['begin']);w.talk_released('button');self.assertEqual(self.calls,['begin','finish'])
        with patch.object(w.global_voice,'held',return_value=True):w.talk_pressed('key');self.assertTrue(w.hold_timer.isActive());w.check_global_hold();self.assertEqual(self.calls[2:],['begin'])
        w.check_global_hold();self.assertEqual(self.calls[2:],['begin','finish'])
    def test_a_hidden_window_records_only_when_allowed(self):
        w=self.w;w.hide();w.talk_pressed('button');self.assertEqual(self.calls,[])
        w.tray_voice.blockSignals(True);w.tray_voice.setChecked(True);w.talk_pressed('button');self.assertEqual((self.calls,w.background_origin),(['begin'],'hotkey'));self.assertTrue(w.background_authorized('hotkey'))
    def test_stop_key_and_changing_keys(self):
        w=self.w;stopped=[];w.stop_talking=lambda:stopped.append(1);w.silence_pressed();self.assertEqual(stopped,[1])
        with patch.object(hotkey.GlobalKey,'enable') as enable:
            w.stop_key.take('Pause');self.assertEqual((w.global_stop.combo,settings.load(w.settings_path)['stop_key'],enable.call_count),('Pause','Pause',1))
            w.talk_key.take('Pause');self.assertEqual((w.talk_key.key,w.global_voice.combo),('Ctrl+Alt+F9','Ctrl+Alt+F9'))
            w.stop_key.clear.click();self.assertEqual((w.global_stop.combo,settings.load(w.settings_path)['stop_key']),('',''))
        with patch.object(hotkey.GlobalKey,'enable',side_effect=OSError('Pause is taken')):w.stop_key.take('Pause')
        self.assertEqual((w.stop_key.key,w.global_stop.combo,w.voice_status.text()),('','','Pause is taken'))
    def test_the_choice_is_kept_and_a_refused_key_does_not_forget_it(self):
        w=self.w
        with patch.object(hotkey.GlobalKey,'enable'):w.hotkey_enabled.setChecked(True)
        self.assertTrue(settings.load(w.settings_path)['talk_key_on']);w.global_hold.setChecked(True);w.save_settings()
        saved=settings.load(w.settings_path);self.assertTrue(saved['talk_key_on'] and saved['talk_hold'])
        with patch.object(sys,'platform','linux'):w.hotkey_enabled.setChecked(False);w.hotkey_enabled.setChecked(True)
        self.assertFalse(w.hotkey_enabled.isChecked())
    def test_field_reads_the_pressed_key(self):
        from PySide6.QtCore import QEvent,Qt
        from PySide6.QtGui import QKeyEvent
        from sc_copilot.keys_qt import KeyField
        field=KeyField('',empty=True);got=[];field.picked.connect(got.append);M=Qt.KeyboardModifier
        def press(key,mods=M.NoModifier):field.button.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress,key,mods))
        field.button.setChecked(True);press(Qt.Key.Key_Control,M.ControlModifier);self.assertEqual(got,[]);press(Qt.Key.Key_W);self.assertIn('Hold Ctrl or Alt',field.note.text());self.assertTrue(field.button.isChecked())
        press(Qt.Key.Key_F8,M.ControlModifier);self.assertEqual((got,field.button.text()),(['Ctrl+F8'],'Ctrl+F8'))
        field.button.setChecked(True);press(Qt.Key.Key_Escape);self.assertEqual((got,field.button.isChecked()),(['Ctrl+F8'],False))


if __name__=='__main__':unittest.main()
