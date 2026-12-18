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

    def test_requirements_and_travel(self):
        values = ['1000','100','30','0','0','30','200','40','10']
        a = ('Mining', values, 'Ready or unnecessary')
        b = ('Hauling', ['400','0','30','0','0','0','0','0','0'], a[2])
        report = compare([a,b], [], ['40','10'])
        self.assertIn('700 aUEC/h', report)
        self.assertIn('Offer B has', report)
        self.assertIn('Offer A has', compare([(a[0], values[:5]+['0']+values[6:], a[2]), b], [], ['40','10']))
        report = compare([a, (b[0], b[1], 'Missing')], [], ['39','9'])
        for reason in ('No recommendation', 'fuel short', 'cargo space short', 'equipment missing'):
            self.assertIn(reason, report)
        self.assertIn('only feasible', compare([a, b], [], ['39','10']))
        self.assertIn('equipment unconfirmed', compare([(a[0], values, 'Unconfirmed'), b], [], ['40','10']))
        for invalid in ('', '-1', '101'):
            with self.assertRaises(ValueError):
                compare([a,b], [], [invalid,'10'])

    def test_ranking_and_history(self):
        a = ('Mining','1000','100','60','50','500')
        b = ('Hauling','250','0','30','0','0')
        history = [dict(kind='Mining', outcome='Record closed', result='Successful',
                        departed='a', arrived='b', revenue=120, expenses=20, duration_seconds=3600)] * 3
        def planned(pair, records):
            offers = [(row[0], [*row[1:], '0','0','0','0'], 'Ready or unnecessary') for row in pair]
            return compare(offers, records, ['0','0'])
        report = planned([a,b],history)
        self.assertIn('Offer B has', report)
        self.assertIn('100 aUEC/h (3 timed)', report)
        self.assertIn('100.0%', report)
        self.assertIn('too few timed records', report)
        self.assertIn('same expected', planned([b,b],[]))
        bad = ('Mining','0','10','5','0','0')
        self.assertIn('No feasible', planned([bad,bad],[]))

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt required')
    def test_dialog(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication, QWidget, QDialog, QComboBox, QLineEdit, QPushButton, QPlainTextEdit
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        ledger = MissionLedger()
        from sc_copilot.installed_loadout import save
        from PySide6.QtWidgets import QLabel
        save(ledger, 'Test', ('', 'Cooler', ''))
        parent.owner = SimpleNamespace(hud_history=SimpleNamespace(ship='Test'), mission_ledger=ledger)
        store_for(ledger).save('Test', Preferences(('Mining',)))
        from sc_copilot.mission_specs import Stock
        with patch.object(QDialog,'exec',return_value=0), patch(
                'sc_copilot.mission_specs.lookup', return_value=Stock('Test', 12)):

            open_comparison(parent)
        dialog = parent.findChild(QDialog)
        self.assertEqual(sum('check Mining laser' in label.text() for label in dialog.findChildren(QLabel)), 2)
        fields = dialog.findChildren(QLineEdit)
        for box in dialog.findChildren(QComboBox):
            if box.accessibleName().endswith('equipment'):
                box.setCurrentIndex(1)
        inputs = ['50','10'] + ['100','0','20','0','0','10','0','50','10']*2
        for field, value in zip(fields, inputs, strict=True):
            field.setText(value)
        buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
        buttons['Empty hold · use 12 SCU'].click()
        self.assertEqual(fields[1].text(), '12')
        self.assertEqual(fields[0].text(), '50')
        buttons['Compare expected returns'].click()
        output = dialog.findChild(QPlainTextEdit)
        self.assertIn('200 aUEC/h', output.toPlainText())
        self.assertIn('same expected', output.toPlainText())
        fields[0].clear()
        self.assertEqual(output.toPlainText(), '')
        self.assertIsNone(ledger.active)
        parent.owner.private_conversation = SimpleNamespace(isChecked=lambda: True)
        with patch('PySide6.QtWidgets.QMessageBox.information') as info:
            open_comparison(parent)
            info.assert_called_once()
        parent.close()
