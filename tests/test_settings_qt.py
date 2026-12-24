"""The Settings pages: every setting reachable, search, narrow windows and the sliding switch."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class SettingsPagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def pages(self):
        from PySide6.QtWidgets import QLineEdit,QPushButton
        from sc_copilot.sections_qt import heading
        from sc_copilot.settings_qt import SettingsPages,Switch
        pages=SettingsPages();voice=pages.addPage('Voice','Sound.');ai=pages.addPage('Local AI','Model.');self.addCleanup(pages.deleteLater)
        voice.addRow(heading('Volume'));voice.addRow('Loudness',QLineEdit());voice.addRow(heading('Radio'));voice.addRow(Switch('Helmet sound'))
        voice.addRow(QPushButton('Hear it'));voice.addRow(QPushButton('Stop it'));ai.addRow(heading('Model setup'));ai.addRow('Ollama model',QLineEdit());return pages

    def test_headings_open_cards_and_neighbouring_buttons_share_a_line(self):
        voice=self.pages().widget(0)
        self.assertEqual([card.title for card in voice.cards],['Volume','Radio']);self.assertEqual(voice.cards[1].buttons.count(),2);self.assertEqual(voice.cards[1].form.rowCount(),2)

    def test_search_finds_a_setting_on_another_page(self):
        pages=self.pages();pages.search.setText('OLLAMA')
        self.assertEqual(pages.tabText(pages.currentIndex()),'Local AI');self.assertTrue(pages.menu.items[1].isChecked());self.assertFalse(pages.menu.items[0].found)
        pages.search.setText('helmet');self.assertEqual(pages.currentIndex(),0);self.assertEqual([card.isHidden() for card in pages.widget(0).cards],[True,False])
        pages.search.setText('zebra');self.assertFalse(pages.none.isHidden());self.assertTrue(pages.stack.isHidden())
        pages.search.clear();self.assertTrue(pages.none.isHidden());self.assertFalse(pages.stack.isHidden())
        self.assertFalse(any(card.isHidden() for i in range(2) for card in pages.widget(i).cards));self.assertTrue(all(item.found for item in pages.menu.items))

    def test_menu_picks_a_page_and_every_page_has_an_icon(self):
        from sc_copilot.settings_qt import ICONS
        pages=self.pages();seen=[];pages.currentChanged.connect(seen.append);pages.menu.items[1].click()
        self.assertEqual((pages.currentIndex(),seen),(1,[1]));self.assertTrue(all(title in ICONS for title in pages.titles))

    def test_a_narrow_window_keeps_icons_and_never_hides_a_search(self):
        pages=self.pages();pages.resize(1400,700);pages.fit();self.assertFalse(pages.narrow);wide=pages.side.width()
        pages.search.setText('ollama');pages.resize(400,700);pages.fit()
        self.assertTrue(pages.narrow);self.assertLess(pages.side.width(),wide);self.assertEqual(pages.menu.items[0].toolTip(),'Voice')
        self.assertEqual(pages.search.text(),'');self.assertFalse(any(card.isHidden() for card in pages.widget(0).cards))

    def test_long_button_words_go_on_below_instead_of_being_cut(self):
        from PySide6.QtWidgets import QPushButton
        words='Check voice configuration (no recording or playback)';pages=self.pages();page=pages.widget(0);button=QPushButton(words);page.addRow(button)
        pages.resize(330,600);pages.show();[self.app.processEvents() for _ in range(5)]
        self.assertIn('\n',button.text());self.assertEqual(button.text().replace('\n',' '),words);self.assertGreaterEqual(button.width(),button.sizeHint().width())
        pages.resize(1200,600);[self.app.processEvents() for _ in range(5)];self.assertEqual(button.text(),words)

    def test_switch_is_a_check_box_that_wraps(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QCheckBox
        from sc_copilot.settings_qt import Switch
        switch=Switch('Download the listening model by itself when Nexus opens and no folder is set');self.addCleanup(switch.deleteLater)
        self.assertIsInstance(switch,QCheckBox);self.assertGreater(switch.heightForWidth(200),switch.heightForWidth(2000))
        switch.resize(300,80);QTest.mouseClick(switch,Qt.MouseButton.LeftButton);self.assertTrue(switch.isChecked());self.assertEqual(switch.k,1.0)
        QTest.keyClick(switch,Qt.Key.Key_Space);self.assertFalse(switch.isChecked());self.assertEqual(switch.k,0.0)

    def test_window_fits_sideways_and_keeps_warnings_in_view(self):
        from PySide6.QtWidgets import QCheckBox
        from sc_copilot import desktop
        from sc_copilot.settings_qt import Switch
        with tempfile.TemporaryDirectory() as folder,patch.object(desktop,'DATA',Path(folder)):
            w=desktop.Window()
            try:
                w.resize(860,800);w.show();w.tabs.setCurrentWidget(w.settings_tab);pages=w.settings_sections
                self.assertEqual(w.ui_font_size.value(),19)
                for i in range(pages.count()):
                    pages.setCurrentIndex(i);self.app.processEvents()
                    self.assertEqual(pages.widget(i).horizontalScrollBar().maximum(),0,pages.tabText(i))
                    self.assertTrue(all(isinstance(box,Switch) for box in pages.widget(i).findChildren(QCheckBox)),pages.tabText(i))
                self.assertTrue(w.glance.lights.isHidden());self.assertFalse(w.glance.headline.isHidden())
                w.glance_view_button.setChecked(True);self.assertFalse(w.glance.lights.isHidden());w.glance_view_button.setChecked(False);self.assertTrue(w.glance.lights.isHidden())
                w.tabs.setCurrentIndex(0);self.assertFalse(w.glance.lights.isHidden())
            finally:w.close();self.app.processEvents()

    def test_a_wide_page_shows_two_columns_and_goes_back_to_one(self):
        from sc_copilot.settings_qt import PAGE_WIDTH
        pages=self.pages();page=pages.widget(0);column=page.column;settle=lambda:[self.app.processEvents() for _ in range(5)]
        first,second=page.cards;pages.resize(3200,900);pages.show();settle()
        self.assertGreater(column.width(),PAGE_WIDTH);self.assertLess(first.x(),second.x());self.assertEqual(first.y(),second.y())
        pages.search.setText('helmet');settle();self.assertTrue(first.isHidden());pages.search.clear();settle();self.assertEqual(first.y(),second.y())
        pages.resize(900,900);settle()
        self.assertEqual(first.x(),second.x());self.assertLess(first.y(),second.y());self.assertLessEqual(first.width(),column.width())

    def test_a_page_too_narrow_for_two_keeps_its_cards_at_one_width(self):
        from sc_copilot.settings_qt import PAGE_WIDTH,CardColumn
        from sc_copilot.sections_qt import heading
        column=CardColumn();self.addCleanup(column.deleteLater)
        column.addRow(heading('One'));column.addRow(heading('Two'))
        column.two=lambda:False;column.resize(PAGE_WIDTH+200,400);column.show();[self.app.processEvents() for _ in range(5)]
        self.assertEqual([card.width() for card in column.cards],[PAGE_WIDTH,PAGE_WIDTH]);self.assertEqual(column.cards[0].x(),100)

if __name__=='__main__':unittest.main()
