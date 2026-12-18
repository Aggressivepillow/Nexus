import importlib.util
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from sc_copilot.mission_offers import compare, estimate, open_comparison
from sc_copilot.mission_lifecycle import MissionLedger
from sc_copilot.mission_recommendations import Preferences, store_for


class OfferTests(unittest.TestCase):
    def test_costs_and_risk(self):
        self.assertEqual(estimate('1000','100','30','25','200'), (900,-300,600,1200))
        self.assertEqual(estimate('1000','100','30','100','200')[2], -300)
        self.assertEqual(estimate('1000','100','30','0','200')[2], 900)

    def test_invalid(self):
        for index, value in enumerate(('-1','','0','101','1.5')):
            values = ['100','0','60','10','0']
            values[index] = value
            with self.assertRaises(ValueError):
                estimate(*values)

    def test_ranking_and_history(self):
        a = ('Mining','1000','100','60','50','500')
        b = ('Hauling','250','0','30','0','0')
        history = [dict(kind='Mining', outcome='Record closed', result='Successful',
                        departed='a', arrived='b', revenue=120, expenses=20, duration_seconds=3600)] * 3
        report = compare([a,b],history)
        self.assertIn('Offer B has', report)
        self.assertIn('100 aUEC/h (3 timed)', report)
        self.assertIn('100.0%', report)
        self.assertIn('too few timed records', report)
        self.assertIn('same expected', compare([b,b],[]))
        bad = ('Mining','0','10','5','0','0')
        self.assertIn('Neither', compare([bad,bad],[]))

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt required')
    def test_dialog(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication, QWidget, QDialog, QLineEdit, QPushButton, QPlainTextEdit
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        ledger = MissionLedger()
        parent.owner = SimpleNamespace(hud_history=SimpleNamespace(ship='Test'), mission_ledger=ledger)
        store_for(ledger).save('Test', Preferences(('Mining',)))
        with patch.object(QDialog,'exec',return_value=0):
            open_comparison(parent)
        dialog = parent.findChild(QDialog)
        fields = dialog.findChildren(QLineEdit)
        for field, value in zip(fields, ['100','0','30','0','0']*2, strict=True):
            field.setText(value)
        dialog.findChild(QPushButton).click()
        output = dialog.findChild(QPlainTextEdit)
        self.assertIn('200 aUEC/h', output.toPlainText())
        fields[0].clear()
        self.assertEqual(output.toPlainText(), '')
        self.assertIsNone(ledger.active)
        parent.owner.private_conversation = SimpleNamespace(isChecked=lambda: True)
        with patch('PySide6.QtWidgets.QMessageBox.information') as info:
            open_comparison(parent)
            info.assert_called_once()
        parent.close()
