import os,tempfile,unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(find_spec('PySide6'),'PySide6 not installed')
class SideTextTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([])
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        patched=patch.object(desktop,'DATA',Path(self.folder.name));patched.start();self.addCleanup(patched.stop)
        self.window=self.start(desktop)
        self.desktop=desktop

    def start(self,desktop):
        window=desktop.Window();window.show();self.addCleanup(window.close);self.settle();return window

    def settle(self):
        for _ in range(3):self.app.processEvents()

    def test_off_at_first_and_only_a_press_is_remembered(self):
        w=self.window
        self.assertFalse(w.side_text.shown);self.assertFalse(w.output.isVisibleTo(w))
        w.side_text.open();self.assertTrue(w.output.isVisibleTo(w))
        self.assertNotEqual(w.window_settings.value('side_text'),'1')
        w.side_text.button.click();w.side_text.button.click()
        self.assertEqual(w.window_settings.value('side_text'),'1')
        w.window_settings.sync()
        self.assertTrue(self.start(self.desktop).side_text.shown)

    def test_new_text_marks_the_button_unless_it_was_asked_for(self):
        from sc_copilot.side_text_qt import NAME,UNREAD
        w=self.window
        w.output.appendPlainText('A note nobody asked for.')
        self.assertFalse(w.side_text.shown);self.assertEqual(w.side_text.button.text(),UNREAD)
        w.side_text.expect();w.output.appendPlainText('The answer.')
        self.assertTrue(w.side_text.shown);self.assertEqual(w.side_text.button.text(),NAME)

    def test_results_stay_hidden_from_tab_to_tab(self):
        w=self.window
        for page in (w.knowledge_page,w.diagnostics_page):
            w.tabs.setCurrentWidget(page);self.settle()
            self.assertFalse(w.diagnostics_log.isVisibleTo(w))
        w.side_text.button.click();self.assertTrue(w.diagnostics_log.isVisibleTo(w))


if __name__=='__main__':unittest.main()
