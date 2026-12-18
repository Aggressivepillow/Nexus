import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sc_copilot.installed_loadout import read, save, open_loadout
from sc_copilot.mission_lifecycle import MissionLedger


class LoadoutTests(unittest.TestCase):
    def test_reopen_and_clear_one_ship(self):
        with TemporaryDirectory() as root:
            path = Path(root) / 'history.sqlite3'
            ledger = MissionLedger(path)
            items = ('2 × lasers\nMissiles', 'Cooler', 'Tractor beam')
            save(ledger, 'Alpha', items)
            save(ledger, 'Beta', ('', '', 'Tools'))
            reopened = MissionLedger(path)
            self.assertEqual(read(reopened, 'ALPHA')[1:], items)
            with self.assertRaises(ValueError):
                save(reopened, 'Alpha', ('x'*4097, '', ''))
            self.assertEqual(read(ledger, 'Alpha')[1:], items)
            save(reopened, 'Alpha', ('', ' ', ''))
            self.assertIsNone(read(ledger, 'Alpha'))
            self.assertEqual(read(ledger, 'Beta')[3], 'Tools')

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt required')
    def test_dialog_and_guards(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication, QDialog, QWidget, QDialogButtonBox, QPlainTextEdit
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        ledger = MissionLedger()
        owner = SimpleNamespace(hud_history=SimpleNamespace(ship='Alpha'), mission_ledger=ledger)
        def edit(dialog):
            dialog.findChild(QPlainTextEdit).setPlainText('Laser')
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
        with patch.object(QDialog, 'exec', edit):
            open_loadout(parent, owner)
        self.assertEqual(read(ledger, 'Alpha')[1], 'Laser')
        def review(dialog):
            self.assertTrue(all(f.isReadOnly() for f in dialog.findChildren(QPlainTextEdit)))
            self.assertEqual(dialog.findChild(QPlainTextEdit).toPlainText(), 'Laser')
        with patch.object(QDialog, 'exec', review):
            open_loadout(parent, owner, 'Alpha')
        def switch(dialog):
            owner.hud_history.ship = 'Beta'
            edit(dialog)
        with patch.object(QDialog, 'exec', switch):
            open_loadout(parent, owner)
        self.assertIsNone(read(ledger, 'Beta'))
        owner.private_conversation = SimpleNamespace(isChecked=lambda: True)
        with patch('PySide6.QtWidgets.QMessageBox.information'), patch('sc_copilot.installed_loadout.read') as lookup:
            open_loadout(parent, owner)
            lookup.assert_not_called()
        parent.close()
