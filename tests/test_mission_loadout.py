import importlib.util
import os
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sc_copilot.installed_loadout import read, save, open_loadout, load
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
        from PySide6.QtWidgets import QApplication, QDialog, QWidget, QComboBox, QDialogButtonBox, QPlainTextEdit
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        ledger = MissionLedger()
        owner = SimpleNamespace(hud_history=SimpleNamespace(ship='Alpha'), mission_ledger=ledger)
        def edit(dialog):
            dialog.findChild(QPlainTextEdit).setPlainText('Laser')
            dialog.findChild(QComboBox).setCurrentText('Cooler')
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
        with patch.object(QDialog, 'exec', edit):
            open_loadout(parent, owner)
        self.assertEqual(read(ledger, 'Alpha')[1], 'Laser')
        def review(dialog):
            self.assertEqual(dialog.findChild(QComboBox).currentText(), 'Cooler')
            self.assertFalse(dialog.findChild(QComboBox).isEnabled())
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

    def test_missing_part_recommendations(self):
        from sc_copilot.core import Knowledge
        from sc_copilot.manual_awareness import ManualAwareness
        from sc_copilot.mission_recommendations import Preferences, store_for, recommendation_report
        with TemporaryDirectory() as root:
            kb = Knowledge(Path(root) / 'kb.sqlite')
            port = dict(name='Arm', editable=True, sizes=dict(min=1,max=2),
                        compatible_types=[dict(type='WeaponMining')])
            with kb.connect() as db:
                def add(category, name, version='v1', **attrs):
                    body = json.dumps(dict(name=name, version=version, **attrs))
                    db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (category,name,body,'fixture',version))
                add('ships','Miner',ports=[port])
                for name, size, version in [('Old',1,'v0'), ('Large',3,'v1'), ('Installed',1,'v1'),
                                            ('Valid',2,'v1'), ('Unknown',None,'v1')]:
                    add('items_WeaponMining',name,version,type='WeaponMining',size=size,required_tags=[])
            path = Path(root) / 'history.db'
            save(MissionLedger(path),'Miner',('Installed','',''),{'Mining':'Mining laser'})
            ledger = MissionLedger(path)
            self.assertEqual(load(ledger,'miner')[1], {'Mining':'Mining laser'})
            self.assertEqual(load(ledger,'Other')[1], {})
            owner = SimpleNamespace(kb=kb, hud_history=SimpleNamespace(ship='Miner'),
                                    manual_awareness=ManualAwareness())
            store_for(ledger).save('Miner', Preferences(('Mining','Combat'),('Mining',)))
            for kind, amount in [('Mining',900),('Combat',100)]:
                ledger.session_records.extend([dict(ship='Miner',closed='today',kind=kind,
                    revenue=amount,expenses=0,departed='a',arrived='b',duration_seconds=3600,
                    outcome='Record closed',result='Successful')]*3)
            report = recommendation_report(owner,ledger,10)
            self.assertIn('Historical candidate: Combat', report)
            self.assertIn('Valid on Arm (v1)',report)
            for name in ('Old','Large','Installed','Unknown'):
                self.assertNotIn(name+' on Arm',report)
            store_for(ledger).save('Miner', Preferences(('Mining',)))
            self.assertIn('No recommendation', recommendation_report(owner,ledger,10))
            save(ledger,'Miner',('','',''),{})
            self.assertIn('Historical candidate: Mining',recommendation_report(owner,ledger,10))
