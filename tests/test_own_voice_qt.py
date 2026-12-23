"""Settings > Voice > Your own voices, with every dialog answered by the test."""
import contextlib
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

QT=importlib.util.find_spec('PySide6') and importlib.util.find_spec('numpy')
if QT:
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    import numpy as np
    from PySide6.QtWidgets import QApplication,QFormLayout,QMessageBox,QPushButton,QWidget
    from sc_copilot import own_voice_qt,pocket_voice

YES=None if not QT else QMessageBox.StandardButton.Yes
NO=None if not QT else QMessageBox.StandardButton.No


@unittest.skipUnless(QT,'n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI')
class OwnVoiceSettings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.dir=Path(temp.name)
        self.patch(own_voice_qt,'DATA',self.dir);self.patch(own_voice_qt,'ready',lambda window:True)
        self.messages=[];self.spoken=[]
        test=self
        class Window(QWidget):
            buttons=[];wake_armed=False;recorder=mock.Mock(stream=None);mic=mock.Mock(currentData=lambda:None)
            pauses=0
            @contextlib.contextmanager
            def hold_listening(self):
                self.pauses+=1;self.wake_armed=False      # as Window does for a listener that only waits
                yield
            def settings_message(self,text):test.messages.append(text)
            def stop_speech(self):return True
            def speak(self,text):test.spoken.append(text)
            def run_job(self,work,finished,progress=None,label=None):
                finished(str(work(progress)));return True
        self.window=Window();self.window.buttons=[];own_voice_qt.build(self.window,QFormLayout(self.window),'')

    def patch(self,target,name,value):
        patch=mock.patch.object(target,name,value);patch.start();self.addCleanup(patch.stop)

    def answers(self,*values):
        self.patch(own_voice_qt.QMessageBox,'question',mock.Mock(side_effect=values))

    def press(self,label):
        next(b for b in self.window.findChildren(QPushButton) if b.text().startswith(label)).click()

    def speech(self):
        return (0.3*np.sin(np.arange(24000*8)/20)).astype(np.float32)

    def test_no_permission_no_voice(self):
        self.answers(NO);self.patch(own_voice_qt,'capture',mock.Mock(side_effect=AssertionError))
        self.press('Record a new voice');self.assertEqual(pocket_voice.listing(self.dir),{})

    def test_record_name_test_and_delete(self):
        self.answers(YES,YES,YES);self.patch(own_voice_qt,'capture',lambda device:self.speech())
        self.patch(own_voice_qt.QInputDialog,'getText',lambda *a:('Me',True))
        self.press('Record a new voice')
        self.assertEqual(list(pocket_voice.listing(self.dir).values()),['Me']);self.assertEqual(self.window.own_voice.currentText(),'Me')
        self.press('Test the chosen voice');self.assertEqual(len(self.spoken),1)
        self.press('Delete the chosen voice')
        self.assertEqual(pocket_voice.listing(self.dir),{});self.assertEqual(self.window.own_voice.currentData(),'')

    def test_a_silent_recording_is_explained(self):
        self.answers(YES,YES);self.patch(own_voice_qt,'capture',lambda device:np.zeros(24000*20,dtype=np.float32))
        self.press('Record a new voice');self.assertIn('silent',self.messages[-1])

    def test_always_listening_pauses_while_recording(self):
        self.answers(YES,YES);self.patch(own_voice_qt,'capture',lambda device:self.speech());self.patch(own_voice_qt.QInputDialog,'getText',lambda *a:('Me',True))
        self.window.wake_armed=True;self.press('Record a new voice')
        self.assertEqual(self.window.pauses,1);self.assertEqual(list(pocket_voice.listing(self.dir).values()),['Me'])

    def test_a_microphone_in_use_is_not_recorded(self):
        self.window.recorder=mock.Mock();self.patch(own_voice_qt,'capture',mock.Mock(side_effect=AssertionError))
        self.press('Record a new voice');self.assertIn('still in use',self.messages[-1])

    def test_download_shows_size_and_terms_first(self):
        from sc_copilot import pocket_setup
        self.answers(NO);self.press('Download voice copying')
        text=own_voice_qt.QMessageBox.question.call_args.args[2]
        self.assertIn(f'{pocket_setup.SIZE_MB} MB',text);self.assertIn('lawful consent',text)


if __name__=='__main__':
    unittest.main()
