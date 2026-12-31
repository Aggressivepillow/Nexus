import os,tempfile,unittest
from importlib.util import find_spec
from pathlib import Path


@unittest.skipUnless(find_spec('PySide6'),'PySide6 not installed')
class AdvancedButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def page(self):
        from PySide6.QtWidgets import QPushButton
        from sc_copilot.sections_qt import Operations
        page=Operations();self.addCleanup(page.deleteLater);page.resize(900,700)
        page.section('Journal');page.addWidget(QPushButton('Show the journal'));page.more().addWidget(QPushButton('Replay an old game log'))
        page.section('Schedules');page.more().addWidget(QPushButton('Cancel the schedule'))
        page.finish();page.show();self.app.processEvents()
        return page,[card.extra for _,card in page.groups]

    def test_closed_at_first_and_opened_by_a_click(self):
        page,(journal,schedules)=self.page()
        self.assertTrue(journal.body.isHidden());self.assertEqual(journal.head.text(),'Advanced (1)')
        self.assertTrue(page.groups[1][1].body.isHidden())                  # a card with nothing else has no empty gap
        journal.head.click();self.assertTrue(journal.body.isVisible());self.assertTrue(schedules.body.isHidden())
        journal.head.click();self.assertTrue(journal.body.isHidden())

    def test_a_search_opens_only_what_it_finds_and_closes_it_again(self):
        page,(journal,schedules)=self.page()
        page.search.setText('old game log')
        self.assertTrue(journal.body.isVisible());self.assertTrue(page.groups[1][1].isHidden())
        page.search.setText('show the');self.assertTrue(journal.body.isHidden());self.assertFalse(page.groups[0][1].isHidden())
        page.search.clear();journal.head.click();page.search.setText('replay');page.search.clear()
        self.assertTrue(journal.body.isVisible())                           # the player opened it, so it stays

    def test_opening_does_not_move_the_cards(self):
        page,(journal,_)=self.page();page.resize(2400,900);self.app.processEvents()
        before=page.content.placed;journal.head.click();self.app.processEvents();page.content.arrange()
        self.assertEqual(page.content.placed,before)

    def test_the_window_folds_rare_buttons_and_keeps_everything(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QMessageBox,QPushButton
        import sc_copilot.desktop as desktop
        with tempfile.TemporaryDirectory() as folder,patch.object(desktop,'DATA',Path(folder)):
            w=desktop.Window()
            try:
                names=lambda page,shown:{' '.join(b.text().split()) for b in page.findChildren(QPushButton) if not shown or not any(b in m.body.findChildren(QPushButton) for m in page.findChildren(More))}
                from sc_copilot.settings_qt import More
                everyday=names(w.operations,True)
                self.assertLess(len(everyday),45);self.assertIn('Confirm the waiting action',everyday);self.assertNotIn('Replay an old game log',everyday)
                self.assertIn('Replay an old game log',names(w.operations,False))
                self.assertIn('Schedule one Wiki download (internet)',names(w.knowledge_page,False));self.assertLess(len(names(w.knowledge_page,True)),22)
                self.assertTrue(w.knowledge_background.isChecked())
                w.knowledge_background.click();self.assertFalse(w.sync_enabled())
                with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.No):w.knowledge_background.click()
                self.assertFalse(w.sync_enabled());self.assertFalse(w.knowledge_background.isChecked())    # a "no" puts the switch back
                self.assertTrue(w.live_panel.banner);w.live_panel.tick();self.assertTrue(w.live_panel.badge.isHidden())
            finally:w.close();self.app.processEvents()


if __name__=='__main__':unittest.main()
