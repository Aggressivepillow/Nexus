"""Message cards behind the plain chat text, and the main menu beside the pages."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class ChatLogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        from sc_copilot.chat_qt import ChatLog
        self.log=ChatLog();self.log.resize(500,300);self.addCleanup(self.log.deleteLater)

    def who(self,words):
        block=self.log.document().begin()
        while block.isValid():
            if words in block.text():return self.log.kind_of(block)
            block=block.next()
        self.fail(words)

    def test_each_line_knows_who_said_it(self):
        from sc_copilot.chat_qt import CONTROL,NEXUS,NOTE,YOU
        log=self.log;log.appendPlainText('Whisper ready.');log.appendPlainText('\nYou: how is my fuel?');log.appendReply('Fine.\n\n- Hydrogen 64');log.appendReply('Control: Hold clear.')
        log.appendPlainText('Voice command: gear down\nGear is down.');log.appendPlainText('Heard "um" but did not send it.')
        for words,kind in (('Whisper',NOTE),('fuel?',YOU),('Fine',NEXUS),('Hydrogen',NEXUS),('Hold',CONTROL),('Voice command',YOU),('Gear is',NEXUS),('Heard',NOTE)):self.assertEqual(self.who(words),kind,words)
        self.assertTrue(log.toPlainText().startswith('Whisper ready.\n\nYou: how is my fuel?\n\nFine.'));log.show();self.assertFalse(log.grab().toImage().isNull())

    def test_a_streamed_draft_is_replaced_and_notes_after_it_stay_notes(self):
        from sc_copilot.chat_qt import NEXUS,NOTE
        log=self.log;log.appendPlainText('\nYou: hi');log.beginLive();log.appendLive('Hel\nlo');self.assertEqual(self.who('lo'),NEXUS)
        log.appendPlainText('Saved.');self.assertEqual(self.who('Saved'),NOTE);log.appendLive(' there');self.assertEqual(self.who('there'),NEXUS)
        log.endLive();log.appendReply('Hello there.');self.assertNotIn('Hel\nlo',log.toPlainText());self.assertEqual(self.who('Saved'),NOTE);self.assertEqual(self.who('Hello there'),NEXUS)

    def test_trimming_a_long_chat_keeps_the_newest_message_marked(self):
        from sc_copilot.chat_qt import NEXUS
        from sc_copilot.resource_limits import MAX_DISPLAY_BLOCKS
        for i in range(4):self.log.appendPlainText('\n'.join(['note']*(MAX_DISPLAY_BLOCKS//3)))
        self.log.appendReply('Newest answer.');self.assertEqual(self.who('Newest'),NEXUS);self.log.show();self.log.grab()

    def test_menu_follows_the_pages_and_the_mark_stays_in_glance_view(self):
        from sc_copilot import desktop
        with tempfile.TemporaryDirectory() as folder,patch.object(desktop,'DATA',Path(folder)):
            w=desktop.Window()
            try:
                w.ui_font_size.setValue(22);w.resize(1000,800);w.show();items=w.rail.menu.items;self.assertEqual([item.title for item in items],[w.tabs.tabText(i) for i in range(w.tabs.count())])
                self.assertFalse(w.tabs.tabBar().isVisible());items[4].click();self.assertIs(w.tabs.currentWidget(),w.knowledge_page)
                w.tabs.setCurrentIndex(0);self.assertTrue(items[0].isChecked())
                from PySide6.QtWidgets import QScrollArea
                for i in range(w.tabs.count()):
                    w.tabs.setCurrentIndex(i)
                    for _ in range(5):self.app.processEvents()      # a page shown for the first time settles over a few passes
                    for area in w.tabs.findChildren(QScrollArea):
                        if area.isVisible():self.assertEqual(area.horizontalScrollBar().maximum(),0,w.tabs.tabText(i))
                w.glance_view_button.setChecked(True);self.assertFalse(w.rail.isVisible());self.assertTrue(w.core_mark.isVisible())
                w.glance_view_button.setChecked(False);self.assertTrue(w.rail.isVisible() and w.rail.isAncestorOf(w.core_mark))
            finally:w.close();self.app.processEvents()


if __name__=='__main__':unittest.main()
